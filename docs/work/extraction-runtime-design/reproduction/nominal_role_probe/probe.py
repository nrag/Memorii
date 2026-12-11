"""Inspect WordNet derivational links without using them as truth authority."""

from __future__ import annotations

import json
from pathlib import Path
from zipfile import ZipFile


def parse_data(blob: bytes):
    synsets = {}
    for raw in blob.decode("utf-8").splitlines():
        if not raw or not raw[0].isdigit():
            continue
        fields = raw.split("|", 1)[0].split()
        offset, _file_number, part, count_hex = fields[:4]
        word_count = int(count_hex, 16)
        words = tuple(fields[4 + 2 * i].replace("_", " ") for i in range(word_count))
        position = 4 + 2 * word_count
        pointer_count = int(fields[position])
        position += 1
        pointers = tuple(tuple(fields[position + 4 * i:position + 4 * i + 4])
                         for i in range(pointer_count))
        synsets[(part, offset)] = (words, pointers)
    return synsets


def links_for(lemma: str, synsets):
    related = set()
    for (part, _offset), (words, pointers) in synsets.items():
        if part != "v" or lemma not in words:
            continue
        source_index = words.index(lemma) + 1
        for symbol, target_offset, target_pos, lexical_pair in pointers:
            if symbol != "+" or target_pos != "n":
                continue
            source, target = int(lexical_pair[:2], 16), int(lexical_pair[2:], 16)
            if source not in (0, source_index):
                continue
            target_row = synsets.get((target_pos, target_offset))
            if target_row is None:
                continue
            target_words, _ = target_row
            related.update(target_words if target == 0 else target_words[target - 1:target])
    return sorted(related)


def main():
    with ZipFile(Path("/data/wordnet.zip")) as corpus:
        noun = parse_data(corpus.read("wordnet/data.noun"))
        verb = parse_data(corpus.read("wordnet/data.verb"))
    synsets = noun | verb
    links = {word: links_for(word, synsets) for word in ("operate", "own", "inspect", "repair", "join", "leave")}
    samples = [
        ("operator", "operate", True, "The Beacon team operates the Northwind service.", "Northwind service", "Beacon team"),
        ("operator", "operate", False, "The Beacon team operates the Northwind service.", "Beacon team", "Northwind service"),
        ("owner", "own", True, "Lina owns Orion.", "Orion", "Lina"),
        ("owner", "own", False, "Lina owns Orion.", "Lina", "Orion"),
        ("repairer", "inspect", False, "Lina inspects Orion.", "Orion", "Lina"),
        ("inspector", "repair", False, "Lina repairs Orion.", "Orion", "Lina"),
        ("joiner", "leave", False, "Ada left Cedar.", "Ada", "Cedar"),
        ("leaver", "join", False, "Ada joined Cedar.", "Ada", "Cedar"),
    ]
    rows = [dict(predicate=predicate, source_verb=verb, expected=expected, source=source,
                 subject=subject, object=obj, derivation_link=predicate in links[verb])
            for predicate, verb, expected, source, subject, obj in samples]
    print(json.dumps({"links": links, "cases": rows,
                      "note": "Derivational links are sense-ambiguous candidate evidence, not role or fact validation."},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
