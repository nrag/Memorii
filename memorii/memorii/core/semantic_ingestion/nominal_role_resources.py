"""Read selected WordNet, multilingual synset, and NOMLEX resource data.

Assets are supplied and pinned by the host, never shipped by this module.
The resulting inventory enumerates alternatives; it does not decide context.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Literal
from zipfile import ZipFile

from memorii.core.semantic_ingestion.nominal_role_qualification import NominalReading


@dataclass(frozen=True)
class LexicalInventory:
    source_senses: tuple[str, ...]
    nominal_senses: tuple[str, ...]
    readings: tuple[NominalReading, ...]
    resource_fingerprints: tuple[str, ...]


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


def _sha256(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


@dataclass(frozen=True)
class ResourceFile:
    path: Path
    sha256: str

    def verified(self) -> Path:
        if len(self.sha256) != 64 or _sha256(self.path) != self.sha256:
            raise ValueError("lexical resource does not match its selected digest")
        return self.path


@dataclass(frozen=True)
class LanguageIndex:
    """Select direct Princeton WordNet terms or one configured OMW index."""

    language: str
    kind: Literal["wordnet_direct", "omw_synset"]
    omw_member: str | None = None

    def __post_init__(self) -> None:
        if (not self.language or self.kind not in {"wordnet_direct", "omw_synset"}
                or (self.kind == "omw_synset") != (self.omw_member is not None)):
            raise ValueError("language index must name exactly its selected source")


def _index(config: LanguageIndex, wn: dict, omw: ZipFile) -> dict[str, set[tuple[str, str]]]:
    if config.kind == "omw_synset":
        assert config.omw_member is not None
        return language_index(config.omw_member, omw)
    direct = {}
    for key, row in wn.items():
        if key[0] not in {"n", "v"}:
            continue
        for value in row["words"]:
            direct.setdefault(value.casefold(), set()).add(key)
    return direct


def load_nominalized_role_entries(
    *, wordnet: ResourceFile, omw: ResourceFile, nomlex: ResourceFile,
    source_pack: LanguageIndex, target_pack: LanguageIndex, source_lemma: str, nominal_label: str,
) -> LexicalInventory:
    """Derive data for arbitrary supplied words, retaining exact synset IDs.

    This returns candidate mappings, not a selected sense or certification of
    meaning. OMW synset bridges are potentially many-to-many; no missing
    mapping is treated as a contradiction.
    """
    if not source_lemma.strip() or not nominal_label.strip():
        raise ValueError("source lemma and nominal label must be nonempty")
    wn_path, omw_path, nomlex_path = wordnet.verified(), omw.verified(), nomlex.verified()
    with ZipFile(wn_path) as corpus, ZipFile(omw_path) as multilingual:
        wn = data("wordnet/data.noun", corpus) | data("wordnet/data.verb", corpus)
        source_index = _index(source_pack, wn, multilingual)
        target_index = _index(target_pack, wn, multilingual)
    source_senses = {key for key in source_index.get(source_lemma.casefold(), set()) if key[0] == "v"}
    target_senses = {key for key in target_index.get(nominal_label.casefold(), set()) if key[0] == "n"}
    declarations = {}
    for entry in parse(nomlex_path.read_text()):
        if not isinstance(entry, list) or not entry or entry[0] != "NOM":
            continue
        row = fields(entry)
        verb, noun = row.get(":VERB"), row.get(":ORTH")
        if isinstance(verb, str) and isinstance(noun, str):
            declarations.setdefault((verb, noun), []).append(row)
    fingerprints = (wordnet.sha256, omw.sha256, nomlex.sha256)
    result = set()
    for source_sense in source_senses:
        source = wn.get(source_sense)
        if source is None:
            continue
        for symbol, offset, pos, positions in source["pointers"]:
            target_sense = (pos, offset)
            if symbol != "+" or pos != "n" or target_sense not in target_senses:
                continue
            from_index, to_index = int(positions[:2], 16), int(positions[2:], 16)
            if from_index == 0 or to_index == 0:
                continue
            noun = wn[target_sense]
            english_verb = source["words"][from_index - 1]
            english_noun = noun["words"][to_index - 1]
            if source_pack.kind == "wordnet_direct" and english_verb.casefold() != source_lemma.casefold():
                continue
            if target_pack.kind == "wordnet_direct" and english_noun.casefold() != nominal_label.casefold():
                continue
            for declaration in declarations.get((english_verb, english_noun), ()):
                lexical_roles = roles(declaration)
                features = declaration.get(":FEATURES", ())
                alternating = any(isinstance(item, list) and item and item[0] == "SUBJ-OBJ-ALT" for item in features)
                role_map = {"SUBJECT": "subject", "OBJECT": "object", "VERB-NOM": "verb"}
                role = role_map.get(lexical_roles[0], "unknown") if len(lexical_roles) == 1 else "unknown"
                result.add(NominalReading(
                    source_sense=source_sense[1], nominal_sense=offset,
                    role=role, alternating=alternating,
                ))
    return LexicalInventory(
        source_senses=tuple(sorted(key[1] for key in source_senses)),
        nominal_senses=tuple(sorted(key[1] for key in target_senses)),
        readings=tuple(sorted(result, key=lambda item: (
            item.source_sense, item.nominal_sense, item.role, item.alternating,
        ))),
        resource_fingerprints=fingerprints,
    )


@dataclass(frozen=True)
class NominalCandidate:
    """A source-only lexical candidate; still requires source role replay."""

    label: str
    role: Literal["subject", "object"]
    inventory: LexicalInventory


class NominalCandidateLimitExceeded(ValueError):
    """The selected lexical expansion is too ambiguous to enumerate safely."""


def source_nominal_candidates(
    *, wordnet: ResourceFile, omw: ResourceFile, nomlex: ResourceFile,
    source_pack: LanguageIndex, target_pack: LanguageIndex, source_lemma: str,
    max_candidates: int = 64,
) -> tuple[NominalCandidate, ...]:
    """Enumerate arbitrary nominal labels from source lemma and selected packs.

    A limit breach is an error, not a partial successful extraction. A caller
    must still verify parser scope and replay the independent role model before
    considering any candidate for persistence.
    """
    if not source_lemma.strip() or max_candidates <= 0:
        raise ValueError("a source lemma and positive candidate limit are required")
    wn_path, omw_path = wordnet.verified(), omw.verified()
    nomlex.verified()
    with ZipFile(wn_path) as corpus, ZipFile(omw_path) as multilingual:
        wn = data("wordnet/data.noun", corpus) | data("wordnet/data.verb", corpus)
        source_index = _index(source_pack, wn, multilingual)
        target_index = _index(target_pack, wn, multilingual)
    source_senses = {key for key in source_index.get(source_lemma.casefold(), set()) if key[0] == "v"}
    reachable = set()
    for sense in source_senses:
        row = wn.get(sense)
        if row is None:
            continue
        for symbol, offset, pos, positions in row["pointers"]:
            if symbol != "+" or pos != "n":
                continue
            source_index_number = int(positions[:2], 16)
            if not source_index_number:
                continue
            if (source_pack.kind == "wordnet_direct"
                    and row["words"][source_index_number - 1].casefold() != source_lemma.casefold()):
                continue
            reachable.add((pos, offset))
    labels = tuple(sorted(label for label, senses in target_index.items() if senses & reachable))
    if len(labels) > max_candidates:
        raise NominalCandidateLimitExceeded("source lemma exceeds the selected nominal candidate limit")
    candidates = []
    for label in labels:
        inventory = load_nominalized_role_entries(
            wordnet=wordnet, omw=omw, nomlex=nomlex, source_pack=source_pack,
            target_pack=target_pack, source_lemma=source_lemma, nominal_label=label,
        )
        expected = {(s, n) for s in inventory.source_senses for n in inventory.nominal_senses}
        readings = inventory.readings
        roles = {reading.role for reading in readings}
        if (not expected or len(readings) != len(expected)
                or {(reading.source_sense, reading.nominal_sense) for reading in readings} != expected
                or len(roles) != 1 or any(reading.alternating for reading in readings)):
            continue
        role, = roles
        if role == "subject":
            candidates.append(NominalCandidate(label, "subject", inventory))
        elif role == "object":
            candidates.append(NominalCandidate(label, "object", inventory))
    return tuple(candidates)
