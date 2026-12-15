"""Provisional groups of typed occurrences in a single source message."""

from __future__ import annotations

from dataclasses import dataclass, field

from .belief_entity_contracts import ExtractionResult, SourceMessage, SourceSpan
from .context_prompts import _decode
from .context_review import _label
from .participant_typing import _check, _view
from .relationship_evidence import contains, literal_span
from .relationship_prompts import CatalogueMention, MentionGroupingReply


@dataclass(frozen=True)
class MentionGrouping:
    message: SourceMessage
    mentions: tuple[CatalogueMention, ...]
    _spans: tuple[SourceSpan, ...] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        _check(self.message)
        if len(self.mentions) > 64:
            raise ValueError("Mention catalogue exceeds the grouping budget")
        spans: list[SourceSpan] = []
        for item in self.mentions:
            span = literal_span(self.message.text, item.quote, item.occurrence)
            if span is None or span in spans or _label(item.label) is None:
                raise ValueError("Grouping requires distinct typed source occurrences")
            spans.append(span)
        object.__setattr__(self, "_spans", tuple(spans))

    def observation(self) -> dict[str, object]:
        return {
            "source_text": self.message.text,
            "mentions": [dict(index=i, **m.model_dump()) for i, m in enumerate(self.mentions, 1)],
        }

    def bind(self, text: str) -> ExtractionResult:
        reply = MentionGroupingReply.model_validate(_decode(text))
        used: set[int] = set()
        aliases: set[int] = set()
        for group in reply.groups:
            members = (group.representative, *group.aliases)
            if max(members) > len(self.mentions):
                raise ValueError("Unknown group member")
            if len(set(members)) != len(members) or not used.isdisjoint(members):
                raise ValueError("Repeated group member")
            if len({self.mentions[i - 1].label for i in members}) != 1:
                raise ValueError("Group members require the same type")
            evidence = literal_span(self.message.text, group.evidence, group.occurrence)
            if evidence is None or any(not contains(evidence, self._spans[i - 1]) for i in members):
                raise ValueError("Group evidence must cover every occurrence")
            used.update(members)
            aliases.update(group.aliases)

        # Keep the full catalogue intact for replay. Only the detached view uses representatives.
        return _view(self.message, {
            span: self.mentions[i - 1].label for i, span in enumerate(self._spans, 1) if i not in aliases
        })
