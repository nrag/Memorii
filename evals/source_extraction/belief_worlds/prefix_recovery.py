"""Bounded retry and restart on an immutable, branch-local provisional history."""

from __future__ import annotations

from dataclasses import dataclass, field

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ExtractionResult,
    SourceMessage,
)
from memorii.core.semantic_ingestion.grounded_candidates import validate_source
from memorii.core.semantic_ingestion.relationship_guidance import prepare_refinement
from memorii.core.semantic_ingestion.situation_extraction import SituationExtractor

from .diagnostic_history import Prefix
from .discovery_session import _digest


@dataclass(frozen=True)
class AttemptKey:
    request: str
    ordinal: int


@dataclass
class ReplayCursor:
    """Rebuild the prefix from accepted receipts, without serializing a trusted graph."""

    messages: tuple[SourceMessage, ...]
    domain: str
    producer: str
    prefix: Prefix = field(init=False)
    accepted: list[tuple[AttemptKey, ExtractionResult]] = field(default_factory=list, init=False)
    failures: int = field(default=0, init=False)

    def __post_init__(self) -> None:
        allowed = {m.source_id: m for m in self.messages}
        if len(allowed) != len(self.messages) or not self.messages or not self.producer:
            raise ValueError("Missing or repeated delivery or producer")
        self.prefix = Prefix.empty(allowed, reviewed=False)

    def _manifest(self) -> str:
        return _digest([self.producer, self.domain, [m.model_dump(mode="json") for m in self.messages]])

    def request(self) -> tuple[AttemptKey, str]:
        if len(self.accepted) >= len(self.messages) or self.failures >= 2:
            raise ValueError("Replay is complete or retry budget exhausted")
        message = self.messages[len(self.accepted)]
        payload = SituationExtractor(self.domain, joint=False).observation(message)
        del payload["vocabulary"]
        payload.update(self.prefix.query(message))
        wire = _digest(payload)
        identity = _digest([self.producer, message.model_dump(mode="json"), self.prefix.receipt(), wire])
        return AttemptKey(identity, self.failures + 1), wire

    def receive(self, key: AttemptKey, result: ExtractionResult | None) -> None:
        if key != self.request()[0]:
            raise ValueError("Response belongs to another request or attempt")
        if result is None:
            self.failures += 1
            return
        message = self.messages[len(self.accepted)]
        validate_source(message, result)
        detached = prepare_refinement(message, result, (), ())
        if (result.outcome not in {"partial", "complete"} or result.source_evidence
                or len(detached.entities) != len(result.entities)
                or len(detached.relationships) != len(result.relationships)
                or any(x.qualification != "unverified" or x.disposition != "review" for x in result.relationships)):
            raise ValueError("Only detached predictions may advance this replay")
        advanced = self.prefix.predicted(message, result)
        self.accepted.append((key, result))
        self.prefix = advanced
        self.failures = 0

    def checkpoint(self) -> dict:
        return {"manifest": self._manifest(), "accepted": [
            {"request": key.request, "ordinal": key.ordinal, "result": _digest(result.model_dump(mode="json"))}
            for key, result in self.accepted], "failures": self.failures, "prefix": self.prefix.receipt()}

    @classmethod
    def restore(cls, messages: tuple[SourceMessage, ...], domain: str, producer: str, checkpoint: dict,
                archived: dict[str, ExtractionResult]) -> ReplayCursor:
        restored = cls(messages, domain, producer)
        if restored._manifest() != checkpoint["manifest"]:
            raise ValueError("Different stream or implementation")
        for item in checkpoint["accepted"]:
            if item["ordinal"] == 2:
                restored.receive(restored.request()[0], None)
            key, _ = restored.request()
            saved = archived.get(key.request)
            if not saved or _digest(saved.model_dump(mode="json")) != item["result"]:
                raise ValueError("Missing or changed archived reply")
            restored.receive(key, saved)
        failures = checkpoint["failures"]
        if type(failures) is not int or not 0 <= failures <= 2:
            raise ValueError("Invalid retry counter")
        for _ in range(failures):
            restored.receive(restored.request()[0], None)
        if restored.checkpoint() != checkpoint:
            raise ValueError("Checkpoint does not reproduce")
        return restored

    def branch(self, ending: SourceMessage) -> ReplayCursor:
        if len(self.accepted) != len(self.messages):
            raise ValueError("Incomplete opening")
        cursor = ReplayCursor((*self.messages, ending), self.domain, self.producer)
        cursor.accepted = self.accepted.copy()
        # Construct a fresh authorization scope for just this opening and continuation.
        for message, (_, result) in zip(self.messages, self.accepted, strict=True):
            cursor.prefix = cursor.prefix.predicted(message, result)
        return cursor
