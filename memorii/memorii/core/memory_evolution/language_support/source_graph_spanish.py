"""Closed Spanish grammar for source-local entity and relationship proposals."""

from memorii.core.memory_evolution.language_support.source_graph_rules import (
    EventState,
    Frame,
    SourceEntityKind,
    SourcePredicate,
)


def _words(pattern: str) -> str:
    """Make grammar words case-insensitive without weakening name boundaries."""
    return f"(?i:{pattern})"


_WORD = r"[A-ZÀ-ÖØ-Þ][^\W\d_]*(?:[-'’][^\W\d_]+)*"
_NAME = rf"{_WORD}(?: (?:(?:de|del|la|las|los) )?{_WORD}){{0,6}}"
_ACTOR = rf"(?P<actor>{_NAME})"
_PROJECT = rf"(?P<project>{_NAME})"
_SERVICE = rf"(?P<service>{_NAME})"
_TEAM = rf"(?P<team>{_NAME})"
_VENDOR = rf"(?P<vendor>{_NAME})"
_DOCUMENT = rf"(?P<document>{_NAME})"
_INVOICE = r"(?P<document>[A-Z][A-Z0-9]*-\d+)"
_ARTICLE = _words("el|la")
_OWNER = _words("responsable|propietari[oa]|dueñ[oa]")

# Quotation intervals are checked by the common source extractor. These words
# distinguish direct assertions from reported, conditional, or denied claims.
NON_ASSERTION = _words(
    r"\b(?:no|nunca|jamás|tampoco|si|a menos que|siempre que|según|supuestamente|"
    r"presuntamente|quizá(?:s)?|tal vez|podría|debería|quedaría|estaría|sería|"
    r"tendría|se pondría|dijo|dice|afirmó|citó|reportó|informó|se ofreció)\b"
)

_MONTH = "enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre"
_ISO_DATE = r"\d{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])"
_DAY_WORD = (
    "primero|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|trece|catorce|quince|"
    "dieciséis|diecisiete|dieciocho|diecinueve|veinte|veinti(?:uno|dós|trés|cuatro|cinco|séis|siete|ocho|nueve)|"
    "treinta(?: y uno)?"
)
_YEAR_SUFFIX = (
    rf"(?:{_DAY_WORD}|(?:treinta|cuarenta|cincuenta|sesenta|setenta|ochenta|noventa)"
    r"(?: y (?:uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve))?)"
)
_YEAR = rf"(?:\d{{4}}|(?:dos mil|mil novecientos)(?: {_YEAR_SUFFIX})?)"
_WEEKDAY = r"lunes|martes|miércoles|jueves|viernes|sábado|domingo"
_CALENDAR = _words(
    rf"(?:{_ISO_DATE}|(?:(?:{_WEEKDAY}) )?"
    rf"(?:[1-9]|[12]\d|3[01]|{_DAY_WORD}) de (?:{_MONTH}) de {_YEAR})"
)
_RELATIVE = _words(
    rf"(?:esta mañana|esta tarde|esta noche|hoy|ayer|mañana|anoche|anteayer|"
    rf"(?:el )?(?:próximo|pasado|siguiente) (?:{_WEEKDAY}))"
)
_TEMPORAL = rf"(?:{_RELATIVE}|{_CALENDAR})"
_AT_DATE = rf"(?:{_words('el')} (?={_CALENDAR}\b))?"
_TIME = rf"{_AT_DATE}(?P<time>{_TEMPORAL})"
_AT_END = rf"(?: (?<! de ){_TIME})?"


def _link(
    pattern: str,
    roles: tuple[tuple[str, SourceEntityKind], ...],
    predicate: SourcePredicate,
) -> Frame:
    return Frame(pattern, roles, ((predicate, roles[0][0], roles[1][0]),))


def _mention(pattern: str, group: str, kind: SourceEntityKind) -> Frame:
    return Frame(pattern, ((group, kind),), fragment=True)


_OWNERSHIP: tuple[tuple[str, SourceEntityKind], ...] = (("project", "project"), ("actor", "person"))
_OPERATION: tuple[tuple[str, SourceEntityKind], ...] = (("service", "service"), ("team", "team"))
_OWNER_ROLE = (
    _words(r"(?:no )?(?:es|figura como|queda como) (?:(?:el|la) )?")
    + _OWNER
    + " "
    + _words(r"del proyecto|de la iniciativa")
)
_OWNER_OTHER_ROLE = _words(
    r"(?:no )?(?:tiene a su cargo el proyecto|está a cargo del proyecto|lleva el proyecto|"
    r"es propietari[oa] del proyecto)"
)
_CONFIRMED = _words(r"es (?:actualmente )?(?:(?:el|la) )?" + _OWNER + r" del proyecto")
_ROLE_THEN_PROJECT = (
    rf"{_ARTICLE} {_OWNER} {_words('del proyecto|de la iniciativa')} {_PROJECT} {_words('es')} {_ACTOR}"
)
_PROJECT_THEN_OWNER = (
    rf"(?:{_words('el')} )?{_words('proyecto')} {_PROJECT} "
    rf"{_words('(?:no )?(?:está a cargo de|pertenece a|es propiedad de)')} {_ACTOR}"
)
_CLAIM_FRAMES = (
    _link(rf"{_ACTOR} (?:{_OWNER_ROLE}|{_OWNER_OTHER_ROLE}) {_PROJECT}", _OWNERSHIP, "owner"),
    _link(_ROLE_THEN_PROJECT, _OWNERSHIP, "owner"),
    _link(_PROJECT_THEN_OWNER, _OWNERSHIP, "owner"),
    Frame(
        rf"{_ACTOR} {_CONFIRMED} {_PROJECT}, {_words('con')} (?P<reviewer>{_NAME}) {_words('como revisor[ao]?')}",
        (*_OWNERSHIP, ("reviewer", "person")),
        (("owner", "project", "actor"), ("reviewer", "project", "reviewer")),
    ),
    _link(
        rf"(?:{_words('el')} )?{_words('equipo')} {_TEAM} {_words('opera|gestiona')} "
        rf"{_words('el servicio')} {_SERVICE}",
        _OPERATION,
        "operator",
    ),
    _link(
        rf"(?:{_words('el')} )?{_words('servicio')} {_SERVICE} {_words('es operado por|lo opera')} "
        rf"{_words('el equipo')} {_TEAM}",
        _OPERATION,
        "operator",
    ),
    _link(
        rf"(?:{_words('para funcionar|para operar')}, )?(?:{_words('el')} )?{_words('servicio')} {_SERVICE} "
        rf"{_words('depende del servicio|requiere el servicio')} (?P<dependency>{_NAME})",
        (("service", "service"), ("dependency", "service")),
        "depends_on",
    ),
    _link(
        rf"{_ACTOR} {_words('forma parte del equipo|pertenece al equipo|integra el equipo')} {_TEAM}",
        (("actor", "person"), ("team", "team")),
        "member_of",
    ),
    _link(
        rf"(?:{_words('el')} )?{_words('documento')} {_DOCUMENT} "
        rf"{_words('se aplica al proyecto|corresponde al proyecto')} {_PROJECT}",
        (("document", "document"), ("project", "project")),
        "applies_to",
    ),
    Frame(
        rf"(?:{_ARTICLE} )?{_words('proveedor|empresa')} {_VENDOR} {_words('emitió la factura')} {_INVOICE} "
        rf"{_words('con fecha|el')} {_TIME}",
        (("document", "document"), ("vendor", "organization"), ("time", "time_expression")),
        (("issued_by", "document", "vendor"), ("issued_on", "document", "time")),
    ),
    _link(
        rf"(?:{_NAME} {_words('emitió la factura')} {_INVOICE} {_words('con fecha|el')} {_TIME})",
        (("document", "document"), ("time", "time_expression")),
        "issued_on",
    ),
)

_DEADLINE_FRAMES = (
    _link(
        rf"(?:{_ARTICLE} )?{_words('plazo (?:para entregar el|del) proyecto|fecha límite del proyecto')} "
        rf"{_PROJECT} {_words('vence|es|termina')} {_TIME}",
        (("project", "project"), ("time", "time_expression")),
        "deadline",
    ),
    _link(
        rf"(?:{_words('el')} )?{_words('proyecto')} {_PROJECT} {_words('vence|debe entregarse')} {_TIME}",
        (("project", "project"), ("time", "time_expression")),
        "deadline",
    ),
    _link(
        rf"(?P<event>{_words('nos reunimos|se celebró la reunión')}) {_TIME}",
        (("event", "event"), ("time", "time_expression")),
        "occurred_at",
    ),
    _link(
        rf"{_TIME},? {_words('se hizo|se realizó|tuvo lugar')} {_ARTICLE} "
        rf"(?P<event>{_words('traspaso|reunión|entrega')})",
        (("event", "event"), ("time", "time_expression")),
        "occurred_at",
    ),
)

_TOKEN = r"[\w]+(?:[-'’][\w]+)*"
_OBJECT_WORD = rf"(?!{_AT_DATE}{_TEMPORAL}\b|{_words('y|e|o|u|pero|aunque|sino')}\b){_TOKEN}"
_ACTION_OBJECT = rf"{_words('el|la|los|las|un|una|al|a la')} {_OBJECT_WORD}(?: {_OBJECT_WORD}){{0,14}}?"
_INFINITIVE = _words(r"llamar|revisar|redactar|enviar|reiniciar|aprobar|entregar|publicar")
_FUTURE = _words(r"llamará|revisará|redactará|enviará|reiniciará|aprobará|entregará|publicará")
_PAST = _words(r"llamó|revisó|redactó|envió|reinició|aprobó|entregó|publicó")
_PAST_EVENT = (
    rf"(?P<event>{_words('llamó al proveedor')} {_VENDOR}|"
    rf"{_words('reinició el servicio')} {_SERVICE}|(?:{_PAST}) {_ACTION_OBJECT})"
)
_FUTURE_EVENT = (
    rf"(?P<event>{_words('llamará al proveedor')} {_VENDOR}|"
    rf"{_words('reiniciará el servicio')} {_SERVICE}|(?:{_FUTURE}) {_ACTION_OBJECT})"
)


def _action(pattern: str, state: EventState, *, time: bool = True, targets: bool = False) -> Frame:
    roles: list[tuple[str, SourceEntityKind]] = [("actor", "person"), ("event", "event")]
    relations: list[tuple[SourcePredicate, str, str]] = [
        ("assigned_to" if state == "planned" else "performed_by", "event", "actor"),
    ]
    if time:
        roles.append(("time", "time_expression"))
        relations.append(("scheduled_for" if state == "planned" else "occurred_at", "event", "time"))
    if targets:
        roles.extend((("vendor", "organization"), ("service", "service")))
        relations.extend((("counterparty", "event", "vendor"), ("target", "event", "service")))
    return Frame(pattern, tuple(roles), tuple(relations), event_state=state)


_ASSIGNMENTS = (
    _action(rf"{_ACTOR} {_FUTURE_EVENT}{_AT_END}", "planned", targets=True),
    _action(
        rf"{_ACTOR} {_words('se encargará de|tiene previsto|va a|deberá')} "
        rf"(?P<event>{_INFINITIVE} {_ACTION_OBJECT}){_AT_END}",
        "planned",
    ),
    _action(
        rf"{_words('a')} {_ACTOR} {_words('le toca|le corresponde|se le encargó')} "
        rf"(?P<event>{_INFINITIVE} {_ACTION_OBJECT}){_AT_END}",
        "planned",
    ),
    _action(
        rf"{_words('de')} (?:{_ARTICLE} )?"
        rf"(?P<event>{_words('llamada|visita|revisión')} {_words('al|a la|del|de la')} "
        rf"{_OBJECT_WORD}(?: {_OBJECT_WORD}){{0,10}}?) "
        rf"{_words('se encargará|se hará cargo')} {_ACTOR}",
        "planned",
        time=False,
    ),
    _action(rf"{_TIME}, {_ACTOR} {_PAST_EVENT}", "completed", targets=True),
    _action(rf"{_ACTOR} {_PAST_EVENT}{_AT_END}", "completed", targets=True),
)

_CONTEXTUAL_MENTIONS = (
    _mention(rf"\b{_words('proyecto')} {_PROJECT}", "project", "project"),
    _mention(rf"\b{_words('servicio')} {_SERVICE}", "service", "service"),
    _mention(rf"\b{_words('equipo')} {_TEAM}", "team", "team"),
    _mention(rf"\b{_words('proveedor|empresa')} {_VENDOR}", "vendor", "organization"),
    _mention(rf"\b{_words('documento')} {_DOCUMENT}", "document", "document"),
    _mention(rf"\b{_words('factura')} {_INVOICE}", "document", "document"),
    _mention(
        rf"{_ACTOR} {_words('dijo|dice|afirmó|citó|reportó|se ofreció a|quedaría al frente|se pondría en contacto')}\b",
        "actor",
        "person",
    ),
    _mention(
        rf"{_ACTOR} (?:{_OWNER_ROLE}|{_OWNER_OTHER_ROLE}) {_PROJECT}",
        "actor",
        "person",
    ),
    _mention(rf"\b{_ROLE_THEN_PROJECT}", "actor", "person"),
    _mention(rf"\b{_PROJECT_THEN_OWNER}", "actor", "person"),
    _mention(rf"\b{_words('se encargará|se hará cargo')} {_ACTOR}", "actor", "person"),
)

FRAMES = (*_CLAIM_FRAMES, *_DEADLINE_FRAMES, *_ASSIGNMENTS, *_CONTEXTUAL_MENTIONS)
