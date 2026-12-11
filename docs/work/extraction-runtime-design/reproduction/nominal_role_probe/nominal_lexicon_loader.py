"""Build immutable experimental lexical entries from separately supplied assets.

No lexicons are included here. Source and target language indexes are supplied
as pack data; the caller must select a sense independently of a proposed edge.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Literal
from zipfile import ZipFile

from multilingual_probe import data, language_index
from nominalized_role_prototype import LexicalEntry, Lexicon
from nomlex_probe import fields, parse, roles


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
        if not self.language or (self.kind == "omw_synset") != (self.omw_member is not None):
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
) -> Lexicon:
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
                if len(lexical_roles) != 1 or lexical_roles[0] not in {"SUBJECT", "OBJECT", "VERB-NOM"}:
                    continue
                features = declaration.get(":FEATURES", ())
                alternating = any(isinstance(item, list) and item and item[0] == "SUBJ-OBJ-ALT" for item in features)
                result.add(LexicalEntry(
                    language=source_pack.language, source_lemma=source_lemma,
                    source_sense=source_sense[1], nominal_label=nominal_label, nominal_sense=offset,
                    nominal_role=lexical_roles[0], alternating_subject_object=alternating,
                    resource_fingerprints=fingerprints,
                ))
    return Lexicon(tuple(sorted(result, key=lambda item: (
        item.language, item.source_lemma, item.source_sense, item.nominal_label,
        item.nominal_sense, item.nominal_role, item.alternating_subject_object,
    ))))
