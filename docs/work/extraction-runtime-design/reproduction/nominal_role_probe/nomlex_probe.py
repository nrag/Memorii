"""Probe explicit NOMLEX roles; no product predicate mapping is used."""
from __future__ import annotations

import json
import re
from pathlib import Path


def parse(text):
    tokens = re.findall(r'"(?:\\.|[^"\\])*"|[()]|[^()\s]+', text)
    outer = []
    stack = [outer]
    for token in tokens:
        if token == "(":
            child = []
            stack[-1].append(child)
            stack.append(child)
        elif token == ")":
            if len(stack) == 1:
                raise ValueError("unmatched closing paren")
            stack.pop()
        else:
            stack[-1].append(json.loads(token) if token.startswith('"') else token)
    if len(stack) != 1:
        raise ValueError("unclosed entry")
    return outer


def fields(entry):
    result = {}
    position = 1
    while position + 1 < len(entry):
        key = entry[position]
        if isinstance(key, str) and key.startswith(":"):
            result[key] = entry[position + 1]
            position += 2
        else:
            position += 1
    return result


def roles(entry):
    return tuple(sorted({item[0] for item in entry.get(":NOM-TYPE", [])
                         if isinstance(item, list) and item and isinstance(item[0], str)}))


def main():
    rows = [fields(entry) for entry in parse(Path("/data/NOMLEX-plus-clean.1.0").read_text())
            if isinstance(entry, list) and entry and entry[0] == "NOM"]
    cases = [
        ("operate", "operator", "SUBJECT"), ("own", "owner", "SUBJECT"),
        ("employ", "employer", "SUBJECT"), ("employ", "employee", "OBJECT"),
        ("operate", "operation", "VERB-NOM"), ("inspect", "inspector", "SUBJECT"),
        ("repair", "repairer", "SUBJECT"), ("inspect", "repairer", None),
        ("repair", "inspector", None), ("leave", "joiner", None),
        ("join", "leaver", None), ("run", "runner", "SUBJECT"),
    ]
    results = []
    for verb, noun, expected in cases:
        found = [entry for entry in rows if entry.get(":VERB") == verb and entry.get(":ORTH") == noun]
        results.append({"verb": verb, "noun": noun, "expected_role": expected,
                        "entries": [{"roles": roles(entry), "features": entry.get(":FEATURES", [])}
                                    for entry in found]})
    print(json.dumps({"entries": len(rows), "cases": results}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
