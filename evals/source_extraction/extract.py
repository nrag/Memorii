"""Local extraction experiment. Run on a note without any evaluation input."""

from dataclasses import dataclass
from datetime import date
from functools import lru_cache
import re
from typing import Literal

import spacy
from spacy.language import Language
from spacy.tokens import Doc, Span, Token


Category = Literal["mentions", "relations", "actions", "times"]
NAME_WORD = r"[A-ZÁÉÍÓÚÜÑ][^\W\d_]*(?:[-'][^\W\d_]+)*"
NAME = rf"{NAME_WORD}(?: {NAME_WORD})*"
ISO_DATE = r"\b\d{4}-\d{2}-\d{2}\b"
QUOTED_TEXT = re.compile(r'“[^”]*(?:”|$)|«[^»]*(?:»|$)|"[^"]*(?:"|$)', re.DOTALL)


@dataclass(frozen=True, order=True)
class Item:
    category: Category
    values: tuple[str, ...]
    start: int
    end: int


@dataclass(frozen=True)
class RelationRule:
    pattern: re.Pattern[str]
    predicate: str
    subject_type: str
    object_type: str
    required_prefix: re.Pattern[str] | None = None


@dataclass(frozen=True)
class LanguagePack:
    model: str
    relations: tuple[RelationRule, ...]
    non_assertion: re.Pattern[str]
    date_text: re.Pattern[str]
    deadline: re.Pattern[str]
    handoff: re.Pattern[str]
    organization: re.Pattern[str]
    action_verbs: frozenset[str]
    action_object_only: frozenset[str]
    leading_function_words: re.Pattern[str]
    meeting_verb: str
    report_verb: re.Pattern[str]


def relation(
    expression: str,
    predicate: str = "owner",
    subject_type: str = "project",
    object_type: str = "person",
    *,
    prefix: str | None = None,
) -> RelationRule:
    return RelationRule(
        re.compile(expression), predicate, subject_type, object_type,
        re.compile(prefix, re.IGNORECASE) if prefix else None,
    )


SUBJECT = rf"(?P<subject>{NAME})"
OBJECT = rf"(?P<object>{NAME})"
PACKS = {
    "en": LanguagePack(
        model="en_core_web_sm",
        relations=(
            relation(rf"{SUBJECT}(?: project)? owner is (?:not )?{OBJECT}"),
            relation(rf"(?:[Tt]he )?[Pp]roject {SUBJECT} belongs to {OBJECT}"),
            relation(rf"{OBJECT} as the owner of {SUBJECT}", prefix=r"\b(?:recorded|named)\s+$"),
            relation(rf"(?:[Tt]he )?{SUBJECT} service is operated by (?:the )?{OBJECT} team", "operator", "service", "team"),
        ),
        non_assertion=re.compile(r"\b(?:if|unless|not|never|no|might|could|would|supposedly|allegedly)\b", re.IGNORECASE),
        date_text=re.compile(rf"{ISO_DATE}|\b(?:this morning|tomorrow|yesterday)\b", re.IGNORECASE),
        deadline=re.compile(rf"(?:[Tt]he )?(?:[Pp]roject )?{SUBJECT}(?: project)? is due on (?P<date>{ISO_DATE})"),
        handoff=re.compile(r"\bhandoff\b", re.IGNORECASE),
        organization=re.compile(rf"\bvendor (?P<name>{NAME})\b"),
        action_verbs=frozenset({"call", "draft", "handle", "restart", "review", "send"}),
        action_object_only=frozenset({"handle"}),
        leading_function_words=re.compile(r"^(?:(?:the|a|an)\s+)+", re.IGNORECASE),
        meeting_verb="meet",
        report_verb=re.compile(r"\b(?P<name>" + NAME + r") (?:said|claimed|reported)\b"),
    ),
    "es": LanguagePack(
        model="es_core_news_sm",
        relations=(
            relation(rf"{OBJECT} (?:no )?es (?:el |la )?(?:propietari[oa]|responsable) de {SUBJECT}"),
            relation(rf"(?:[Ee]l )?[Pp]royecto {SUBJECT} está a cargo de {OBJECT}"),
            relation(rf"{OBJECT} como responsable de {SUBJECT}", prefix=r"\b(?:registr[eé]|nombr[eé])\s+a\s+$"),
            relation(rf"(?:[Ee]l )?equipo {OBJECT} opera el servicio {SUBJECT}", "operator", "service", "team"),
        ),
        non_assertion=re.compile(r"\b(?:si|salvo|no|nunca|jamás|quizás|podría|supuestamente)\b", re.IGNORECASE),
        date_text=re.compile(rf"{ISO_DATE}|\b(?:esta mañana|mañana|ayer)\b", re.IGNORECASE),
        deadline=re.compile(rf"(?:[Ee]l )?proyecto {SUBJECT} vence el (?P<date>{ISO_DATE})"),
        handoff=re.compile(r"\btraspaso\b", re.IGNORECASE),
        organization=re.compile(rf"\bproveedor (?P<name>{NAME})\b"),
        action_verbs=frozenset({"encargar", "enviar", "llamar", "redactar", "reiniciar", "revisar"}),
        action_object_only=frozenset({"encargar"}),
        leading_function_words=re.compile(r"^(?:(?:de|el|la|los|las|un|una)\s+)+", re.IGNORECASE),
        meeting_verb="reunir",
        report_verb=re.compile(r"\b(?P<name>" + NAME + r") (?:dijo|afirmó|reportó)\b"),
    ),
}


@lru_cache(maxsize=len(PACKS))
def parser(model: str) -> Language:
    return spacy.load(model, exclude=("ner",))


def extract(note: str, language: str) -> set[Item]:
    pack = PACKS.get(language.casefold().split("-", 1)[0])
    if pack is None:
        return set()
    return analyze(parser(pack.model)(note), pack)


def analyze(document: Doc, pack: LanguagePack) -> set[Item]:
    items: set[Item] = set()
    quotations = tuple(QUOTED_TEXT.finditer(document.text))
    for sentence in document.sents:
        start = sentence.start_char
        text = sentence.text.rstrip(" \n.?!")
        report = pack.report_verb.search(text)
        blocked = bool(report or pack.non_assertion.search(text) or sentence.text.endswith("?"))
        blocked |= any(q.start() < sentence.end_char and q.end() > start for q in quotations)
        if report:
            items.add(mention(report, "name", "person", start))
        items.update(relation_items(text, start, pack, blocked))
        action = action_items(sentence, text, pack, blocked)
        items.update(action)
        items.update(time_items(sentence, text, pack, blocked, action))
    return items


def mention(match: re.Match[str], group: str, entity_type: str, offset: int) -> Item:
    start, end = match.span(group)
    return Item("mentions", (entity_type, match[group]), offset + start, offset + end)


def relation_items(text: str, start: int, pack: LanguagePack, blocked: bool) -> set[Item]:
    items: set[Item] = set()
    for rule in pack.relations:
        match = rule.pattern.search(text) if rule.required_prefix or blocked else rule.pattern.fullmatch(text)
        if match is None or (rule.required_prefix is not None and not rule.required_prefix.search(text[:match.start()])):
            continue
        items.add(mention(match, "subject", rule.subject_type, start))
        items.add(mention(match, "object", rule.object_type, start))
        if not blocked and match.end() == len(text):
            items.add(Item("relations", (rule.predicate, match["subject"], match["object"]), start + match.start(), start + match.end()))
    return items


def proper_name(token: Token) -> Span:
    names = [token.i, *(child.i for child in token.children if child.pos_ == "PROPN" and child.dep_ in {"compound", "flat"})]
    return token.doc[min(names):max(names) + 1]


def action_items(sentence: Span, text: str, pack: LanguagePack, blocked: bool) -> set[Item]:
    root = sentence.root
    if root.lemma_ not in pack.action_verbs:
        return set()
    subjects = [child for child in root.children if child.dep_ == "nsubj" and child.pos_ == "PROPN"]
    if len(subjects) != 1:
        return set()
    actor = proper_name(subjects[0])
    items = {Item("mentions", ("person", actor.text), actor.start_char, actor.end_char)}
    if blocked:
        return items
    state = action_state(root)
    if state is None:
        return items
    offset = sentence.start_char
    tail_start = root.idx - offset
    if root.lemma_ in pack.action_object_only:
        tail_start += len(root.text) + 1
        prefix = pack.leading_function_words.match(text[tail_start:])
        if prefix:
            tail_start += prefix.end()
    expression = action_time(text, pack)
    tail_end = expression.start() if expression else len(text)
    target = text[tail_start:tail_end].rstrip()
    if expression:
        target = re.sub(r"\s+(?:on|el)$", "", target)
    if not target or "," in target or "!" in sentence.text:
        return items
    items.add(Item("actions", (state, actor.text, target), offset, offset + len(text)))
    organization = pack.organization.search(text, tail_start)
    if organization:
        items.add(mention(organization, "name", "organization", offset))
    return items


def action_state(root: Token) -> str | None:
    tense = root.morph.get("Tense")
    if "Fut" in tense or any(child.lemma_ == "will" and child.dep_ == "aux" for child in root.children):
        return "planned"
    if "Past" in tense and not any(child.dep_ == "aux" and child.pos_ == "AUX" for child in root.children):
        return "completed"
    return None


def action_time(text: str, pack: LanguagePack) -> re.Match[str] | None:
    dates = list(pack.date_text.finditer(text))
    if len(dates) != 1:
        return None
    match = dates[0]
    if re.fullmatch(ISO_DATE, match[0]):
        try:
            date.fromisoformat(match[0])
        except ValueError:
            return None
    return match


def time_items(sentence: Span, text: str, pack: LanguagePack, blocked: bool, action: set[Item]) -> set[Item]:
    offset = sentence.start_char
    explicit_deadline = pack.deadline.fullmatch(text)
    items = {mention(explicit_deadline, "subject", "project", offset)} if explicit_deadline else set()
    expression = action_time(text, pack)
    if blocked or not expression:
        return items
    event = next((item for item in action if item.category == "actions"), None)
    handoff = pack.handoff.search(text[:expression.start()])
    if explicit_deadline:
        kind, target = "deadline", explicit_deadline["subject"]
    elif event:
        state, _, target = event.values
        kind = "planned" if state == "planned" else "occurred"
    elif sentence.root.lemma_ == pack.meeting_verb:
        kind, target = "occurred", sentence.root.text
    elif handoff and text[expression.end():].startswith(","):
        kind, target = "occurred", handoff[0]
    else:
        return items
    items.add(Item("times", (kind, target, expression[0]), offset + expression.start(), offset + expression.end()))
    return items


def qualify(source_items: set[Item], proposals: set[Item]) -> tuple[set[Item], set[Item], set[Item]]:
    """Compare a controlled bundle with an inventory derived from the source alone."""
    return source_items & proposals, proposals - source_items, source_items - proposals
