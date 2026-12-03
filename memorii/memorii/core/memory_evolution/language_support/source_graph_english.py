"""Closed English frames that bind source graph roles to verbatim spans."""

from __future__ import annotations

from memorii.core.memory_evolution.language_support.source_graph_rules import Frame

# Case-fold keywords without letting them turn uncapitalized words into names.
_NAME_WORD = r"[A-ZÀ-ÖØ-Þ][^\W\d_]*(?:[-’'][^\W\d_]+)*"
_NAME = rf"{_NAME_WORD}(?:\s+{_NAME_WORD}){{0,6}}"
_SUBJECT = rf"(?P<subject>{_NAME})"
_OWNER = rf"(?P<owner>{_NAME})"
_ACTOR = rf"(?P<actor>{_NAME})"
_TEAM = rf"(?P<team>{_NAME})"
_SERVICE = rf"(?P<service>{_NAME})"
_VENDOR = rf"(?P<vendor>{_NAME})"
_DOCUMENT = rf"(?P<document>{_NAME})"
_INVOICE = r"(?P<document>[A-Z][A-Z0-9]*-\d+)"
_ARTICLE = r"(?:(?i:the)\s+)?"
_MONTH = "(?:January|February|March|April|May|June|July|August|September|October|November|December)"
_WEEKDAY = "(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)"
_DAY = r"(?:[1-9]|[12]\d|3[01])(?:st|nd|rd|th)?"
_WRITTEN_DATE = rf"(?:{_DAY}\s+{_MONTH}\s+\d{{4}}|{_MONTH}\s+{_DAY},?\s+\d{{4}})"
_RELATIVE_DATE = rf"(?:today|yesterday|tomorrow|this\s+(?:morning|afternoon|evening)|(?:this|next|last)\s+{_WEEKDAY})"
_TIME = rf"(?P<time>(?i:\d{{4}}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])|{_WRITTEN_DATE}|{_RELATIVE_DATE}))"
_TIME_SUFFIX = rf"(?:\s+(?:(?i:on)\s+)?{_TIME})?"
# Keep an event's lexical span separate from its actor, time, and other clauses.
_ARGUMENT_WORD = r"(?!(?i:and|or|but|if|unless|today|tomorrow|yesterday)\b)[^\W_]+(?:[-’'][^\W_]+)*"
_ARGUMENT = rf"(?i:the|a|an)\s+{_ARGUMENT_WORD}(?:\s+{_ARGUMENT_WORD}){{0,8}}?"
_PLANNED_VERB = r"(?i:review|draft|approve|send|publish|submit|inspect|prepare|update|file)"
_COMPLETED_VERB = r"(?i:reviewed|drafted|approved|sent|published|submitted|inspected|prepared|updated|filed)"

NON_ASSERTION = (
    r"(?i:\b(?:not|never|no|neither|nor|could|might|would|if|unless|"
    r"suppose|imagine|hypothetically|allegedly|reportedly|perhaps|unverified|"
    r"according\s+to|said|says|reported|reports|claimed|claims|quoted)\b|\b\w+n['’]t\b)"
)


def _project_owner(pattern: str) -> Frame:
    return Frame(pattern, (("subject", "project"), ("owner", "person")), (("owner", "subject", "owner"),))


def _service_operator(pattern: str) -> Frame:
    return Frame(pattern, (("service", "service"), ("team", "team")), (("operator", "service", "team"),))


def _deadline(project: str) -> Frame:
    return Frame(
        rf"{_ARTICLE}{project}\s+(?i:is\s+due|has\s+a\s+deadline\s+of|must\s+be\s+delivered)"
        rf"\s+(?:(?i:on|by)\s+)?{_TIME}",
        (("subject", "project"), ("time", "time_expression")),
        (("deadline", "subject", "time"),),
    )


# Preposed and postposed date frames are separate so their capture names remain unique.
FRAMES: tuple[Frame, ...] = (
    _project_owner(rf"{_ARTICLE}(?i:(?:the\s+)?owner\s+of)\s+{_ARTICLE}{_SUBJECT}\s+(?i:project\s+is)\s+{_OWNER}"),
    _project_owner(rf"{_ARTICLE}(?i:owner\s+of\s+(?:the\s+)?project)\s+{_SUBJECT}\s+(?i:is)\s+{_OWNER}"),
    _project_owner(rf"{_OWNER}\s+(?i:owns|is\s+(?:the\s+)?(?:confirmed\s+|current\s+)?owner\s+of)\s+{_ARTICLE}{_SUBJECT}\s+(?i:project)"),
    _project_owner(rf"{_OWNER}\s+(?i:owns|is\s+(?:the\s+)?owner\s+of)\s+{_ARTICLE}(?i:project)\s+{_SUBJECT}"),
    _project_owner(rf"{_ARTICLE}{_SUBJECT}\s+(?i:project\s+(?:(?:owner\s+is)|(?:is\s+(?:now\s+)?owned\s+by)|(?:belongs\s+to)))\s+{_OWNER}"),
    _project_owner(rf"{_ARTICLE}(?i:project)\s+{_SUBJECT}\s+(?i:belongs\s+to|is\s+(?:now\s+)?owned\s+by)\s+{_OWNER}"),
    Frame(
        rf"(?i:for)\s+{_ARTICLE}{_SUBJECT}\s+(?i:project),\s+{_OWNER}\s+(?i:is\s+the\s+owner\s+and)"
        rf"\s+(?P<reviewer>{_NAME})\s+(?i:is\s+the\s+reviewer)",
        (("subject", "project"), ("owner", "person"), ("reviewer", "person")),
        (("owner", "subject", "owner"), ("reviewer", "subject", "reviewer")),
    ),
    _service_operator(rf"{_ARTICLE}{_TEAM}\s+(?i:team\s+operates)\s+{_ARTICLE}{_SERVICE}\s+(?i:service)"),
    _service_operator(rf"{_ARTICLE}{_SERVICE}\s+(?i:service\s+is\s+operated\s+by)\s+{_ARTICLE}{_TEAM}\s+(?i:team)"),
    Frame(
        rf"{_ARTICLE}{_SERVICE}\s+(?i:service\s+(?:relies\s+on|depends\s+on|requires))"
        rf"\s+{_ARTICLE}(?P<dependency>{_NAME})\s+(?i:service)",
        (("service", "service"), ("dependency", "service")),
        (("depends_on", "service", "dependency"),),
    ),
    Frame(
        rf"{_ACTOR}\s+(?i:is\s+part\s+of|belongs\s+to|is\s+a\s+member\s+of)\s+{_ARTICLE}{_TEAM}\s+(?i:team)",
        (("actor", "person"), ("team", "team")),
        (("member_of", "actor", "team"),),
    ),
    Frame(
        rf"(?i:for)\s+{_ARTICLE}{_SUBJECT}\s+(?i:project),\s+"
        rf"(?i:the\s+applicable\s+document\s+is)\s+{_ARTICLE}{_DOCUMENT}",
        (("document", "document"), ("subject", "project")),
        (("applies_to", "document", "subject"),),
    ),
    Frame(
        rf"{_ARTICLE}(?i:document)\s+{_DOCUMENT}\s+(?i:applies\s+to)\s+{_ARTICLE}{_SUBJECT}\s+(?i:project)",
        (("document", "document"), ("subject", "project")),
        (("applies_to", "document", "subject"),),
    ),
    Frame(
        rf"{_ACTOR}\s+(?i:will\s+(?:handle|take\s+care\s+of)|is\s+assigned\s+to\s+handle)\s+{_ARTICLE}"
        r"(?P<event>(?i:(?:vendor|supplier|customer)\s+call))",
        (("actor", "person"), ("event", "event")),
        (("assigned_to", "event", "actor"),),
        event_state="planned",
    ),
    Frame(
        rf"{_ACTOR}\s+(?i:will|is\s+assigned\s+to|is\s+scheduled\s+to)\s+"
        rf"(?P<event>{_PLANNED_VERB}\s+{_ARGUMENT}){_TIME_SUFFIX}",
        (("actor", "person"), ("event", "event"), ("time", "time_expression")),
        (("assigned_to", "event", "actor"), ("scheduled_for", "event", "time")),
        event_state="planned",
    ),
    Frame(
        rf"{_ACTOR}\s+(?P<event>(?i:called|contacted)\s+{_ARTICLE}(?i:vendor|supplier)\s+{_VENDOR}){_TIME_SUFFIX}",
        (("actor", "person"), ("event", "event"), ("vendor", "organization"), ("time", "time_expression")),
        (("performed_by", "event", "actor"), ("counterparty", "event", "vendor"), ("occurred_at", "event", "time")),
        event_state="completed",
    ),
    Frame(
        rf"{_ACTOR}\s+(?P<event>(?i:restarted|stopped|started)\s+{_ARTICLE}{_SERVICE}\s+(?i:service)){_TIME_SUFFIX}",
        (("actor", "person"), ("event", "event"), ("service", "service"), ("time", "time_expression")),
        (("performed_by", "event", "actor"), ("target", "event", "service"), ("occurred_at", "event", "time")),
        event_state="completed",
    ),
    Frame(
        rf"{_ACTOR}\s+(?P<event>{_COMPLETED_VERB}\s+{_ARGUMENT}){_TIME_SUFFIX}",
        (("actor", "person"), ("event", "event"), ("time", "time_expression")),
        (("performed_by", "event", "actor"), ("occurred_at", "event", "time")),
        event_state="completed",
    ),
    Frame(
        rf"(?i:on)\s+{_TIME},\s+{_ACTOR}\s+(?P<event>{_COMPLETED_VERB}\s+{_ARGUMENT})",
        (("actor", "person"), ("event", "event"), ("time", "time_expression")),
        (("performed_by", "event", "actor"), ("occurred_at", "event", "time")),
        event_state="completed",
    ),
    _deadline(rf"{_SUBJECT}\s+(?i:project)"),
    _deadline(rf"(?i:project)\s+{_SUBJECT}"),
    Frame(
        rf"{_ARTICLE}(?P<event>(?i:handoff|briefing|meeting))\s+(?i:took\s+place|occurred|was\s+held)\s+"
        rf"(?:(?i:on)\s+)?{_TIME}",
        (("event", "event"), ("time", "time_expression")),
        (("occurred_at", "event", "time"),),
    ),
    Frame(
        rf"(?i:we|they)\s+(?P<event>(?i:met))\s+(?:(?i:on)\s+)?{_TIME}",
        (("event", "event"), ("time", "time_expression")),
        (("occurred_at", "event", "time"),),
    ),
    Frame(
        rf"{_VENDOR}\s+(?i:issued\s+(?:the\s+)?invoice)\s+{_INVOICE}\s+(?i:on)\s+{_TIME}",
        (("vendor", "organization"), ("document", "document"), ("time", "time_expression")),
        (("issued_by", "document", "vendor"), ("issued_on", "document", "time")),
    ),
    # Scoped or attributed text can support a mention without supporting the relationship.
    Frame(
        rf"\b{_ACTOR}\s+(?i:quoted|said|claimed|reported|offered\s+to|"
        r"(?:did|does|do)\s+not\s+own|would\s+(?:take\s+ownership\s+of|contact))\b",
        (("actor", "person"),),
        fragment=True,
    ),
    Frame(
        rf"\b{_OWNER}\s+(?i:owns)\s+{_ARTICLE}{_SUBJECT}\s+(?i:project)\b",
        (("owner", "person"), ("subject", "project")),
        fragment=True,
    ),
    Frame(rf"\b{_ARTICLE}{_SUBJECT}\s+(?i:project)\b", (("subject", "project"),), fragment=True),
    Frame(rf"\b(?i:project)\s+{_SUBJECT}\b", (("subject", "project"),), fragment=True),
    Frame(rf"\b(?i:vendor|supplier)\s+{_VENDOR}\b", (("vendor", "organization"),), fragment=True),
)
