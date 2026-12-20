"""Direct synthetic reader. The caller owns authorization, transport, budgets and grading."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from datetime import datetime
from typing import TypeVar, get_args

from memorii.core.retrieval.evidence_selection import identifiers
from memorii.core.retrieval.message_records import Link, Message, text, utc
from memorii.core.retrieval.message_search import IdentifierGap

from . import proofs, time_checks
from .models import (
    Chains,
    Challenges,
    Check,
    Comparisons,
    Drafts,
    Judgment,
    Lineages,
    Locations,
    Mode,
    Navigation,
    Observation,
    Original,
    Reading,
    Request,
    Reviews,
    Route,
    Stage,
    Timeline,
    TimelineReading,
    Trial,
    Verdict,
)
from .timeline import locate, organize
from .transport import Reply, decode, render

Transport = Callable[[Request], bytes | None]
_Result = TypeVar("_Result", bound=Reply)


class _Incomplete(Exception):
    """A requested batch was unavailable. It cannot be interpreted as an abstention."""


def _depends_on_gap(claim: Judgment, packet: Observation, gaps: tuple[IdentifierGap, ...]) -> bool:
    # A forwarded copy cannot escape a missing dependency on the original.
    used = set(claim.sources)
    inherited: set[str] = set()
    for msg in reversed(packet.messages):
        if msg.source_id in used:
            inherited.update(e.to_id for e in packet.links if e.kind == "forward" and e.from_id == msg.source_id)
            used.update(inherited)
    fields = (packet.parts[claim.part - 1], claim.statement, claim.explanation,
              *(p.premise for p in claim.passages), *(p.quote for p in claim.passages))
    codes = {code.casefold() for value in fields for code in identifiers(value)}
    for gap in gaps:
        if gap.source_id in inherited or gap.identifier.casefold() in codes:
            return True
        if gap.source_id not in used:
            continue
        # Only exclude material outside complete quoted sentences. A clipped
        # fragment may depend on its surrounding identifier or qualification.
        text = next(m.text for m in packet.messages if m.source_id == gap.source_id)
        boundaries = {0, len(text.encode())}
        for boundary in re.finditer(r"(?<=[.!?。！？])\s+", text):
            boundaries.update(len(text[:i].encode()) for i in boundary.span())
        if any(
            p.start not in boundaries or p.end not in boundaries
            for p in claim.passages if p.source == gap.source_id
        ):
            return True
    return False


def _conflicts(claims: tuple[Judgment, ...]) -> set[int]:
    polarity: dict[str, set[Verdict]] = {}
    for claim in claims:
        if claim.verdict != "unresolved":
            polarity.setdefault(claim.statement.strip(), set()).add(claim.verdict)
    return {c.ordinal for c in claims if len(polarity.get(c.statement.strip(), ())) > 1}


def _original(message: Message, reference_time: datetime) -> Original:
    if message.retained_at > reference_time:
        raise ValueError("Message after cut")
    return Original(
        source_id=message.source_id, text=message.text, retained_at=message.retained_at.isoformat(),
        speaker=message.speaker, source_time=message.source_time.isoformat() if message.source_time else None,
        channel=message.channel, language=message.language,
    )


class Reader:
    def __init__(self, transport: Transport):
        self._transport = transport

    def read(
        self, *, question: str, reference_time: datetime, messages: tuple[Message, ...],
        links: tuple[Link, ...] = (), statements: tuple[str, ...] = (), parts: tuple[str, ...] = (),
        mode: Mode = "routed", language: str | None = None, limitations: tuple[str, ...] = (),
        identifier_gaps: tuple[IdentifierGap, ...] = (), evidence_aware: bool = False,
        trial: Trial | None = None,
        use_locations: bool = False,
    ) -> Reading:
        if type(use_locations) is not bool or (use_locations and trial not in ("timeline", "combined")):
            raise ValueError("Whole-record cues require a history trial")
        if trial is not None and (trial not in get_args(Trial) or evidence_aware is not True):
            raise ValueError("Trials require the evidence-aware reader")
        if mode not in ("draft", "reviewed", "routed", "all") or not text(question) or not utc(reference_time):
            raise ValueError("Invalid reader inputs")
        if not all(isinstance(x, tuple) for x in (messages, links, statements, parts, limitations, identifier_gaps)):
            raise ValueError("Expected frozen reader inputs")
        parts = parts or statements or (question,)
        if (
            any(not text(p) for p in (*statements, *parts))
            or (statements and len(parts) not in (1, len(statements)))
            or (language is not None and not text(language))
        ):
            raise ValueError("Missing question part or statement")
        known = (
            "lexical_only", "optional_channel_unavailable", "context_limited",
            "incomplete_support", "follow_up_exhausted",
        )
        if tuple(x for x in known if x in limitations) != limitations:
            raise ValueError("Invalid packet limitations")
        order = {m.source_id: i for i, m in enumerate(messages)}
        if len(order) != len(messages) or len(set(links)) != len(links) or any(
            link.from_id not in order or link.to_id not in order or order[link.to_id] >= order[link.from_id]
            for link in links
        ):
            raise ValueError("Invalid original or navigation")
        incomplete = "incomplete_support" in limitations
        if type(evidence_aware) is not bool or (identifier_gaps and not incomplete):
            raise ValueError("Invalid support policy")
        if any(
            not isinstance(gap, IdentifierGap) or gap.source_id not in order
            or gap.identifier not in identifiers(messages[order[gap.source_id]].text)
            or type(gap.in_pool) is not bool
            for gap in identifier_gaps
        ):
            raise ValueError("Unbound packet dependency")
        packet = Observation(
            question=question, reference_time=reference_time.isoformat(), language=language,
            messages=tuple(_original(m, reference_time) for m in messages),
            links=tuple(Navigation(from_id=e.from_id, to_id=e.to_id, kind=e.kind) for e in links),
            parts=parts, statements=statements, claims=(), candidates=(),
        )
        return _Run(self._transport, mode, evidence_aware, trial).run(
            packet, incomplete, identifier_gaps, use_locations=use_locations,
        )


class _Run:
    def __init__(self, transport: Transport, mode: Mode, evidence_aware: bool, trial: Trial | None = None):
        self.transport = transport
        self.mode = mode
        self.evidence_aware = evidence_aware
        self.trial: Trial | None = trial
        self.upstream: tuple[str, ...] = ()
        self.checks: list[Check] = []
        self.routes: tuple[Route, ...] = ()
        self.gaps: set[int] = set()
        self.failed: set[int] = set()
        self.locked: set[int] = set()
        self.uncertain_clock: set[int] = set()
        self.corroboration: dict[int, Verdict] = {}

    def call(
        self, stage: Stage, packet: Observation, response: type[_Result], *, parents: tuple[str, ...] | None = None,
    ) -> _Result:
        try:
            request = render(
                stage, packet, self.upstream if parents is None else parents, evidence_aware=self.evidence_aware,
                trial=self.trial,
            )
        except ValueError as exc:
            raise _Incomplete(f"{stage}_withheld") from exc
        try:
            raw = self.transport(request)
        except OSError as exc:
            raise _Incomplete(f"{stage}_unavailable") from exc
        if raw is None:
            raise _Incomplete(f"{stage}_unavailable")
        try:
            batch = decode(request, raw)
        except ValueError as exc:
            raise _Incomplete(f"{stage}_malformed") from exc
        if not isinstance(batch, response):
            raise _Incomplete(f"{stage}_unexpected")
        self.upstream += (hashlib.sha256(raw).hexdigest(),)
        return batch

    def run(
        self, packet: Observation, incomplete_support: bool, dependencies: tuple[IdentifierGap, ...],
        *, use_locations: bool = False,
    ) -> Reading:
        try:
            history = None
            if use_locations:
                history = locate(packet, self.call("locate", packet, Locations))
            elif self.trial in ("timeline", "combined"):
                history = organize(packet, self.call("timeline", packet, Timeline))
            draft = self.call("draft", history or packet, Drafts)
            visible = {m.source_id for m in packet.messages}
            claims = tuple(
                Judgment(
                    ordinal=c.ordinal, statement=c.statement, part=c.part, verdict=c.verdict,
                    explanation=c.explanation, gap=c.gap,
                    sources=tuple(dict.fromkeys(s for s in c.sources if s in visible)), passages=(),
                )
                for c in sorted(draft.claims, key=lambda c: c.ordinal)
            )
            if claims:
                packet = packet.model_copy(update={"claims": claims})
                packet = self.citations(packet, draft)
                if self.mode != "draft":
                    packet = self.clock(packet)
                self.routes = tuple(self.route(old, packet) for old in packet.claims)
                if self.mode in ("routed", "all"):
                    packet = self.decide(packet)
        except _Incomplete as exc:
            return Reading(
                complete=False, failure=str(exc), judgments=(), uncovered=packet.parts,
                routes=self.routes, checks=tuple(self.checks),
            )
        conflicts = _conflicts(packet.claims) if self.evidence_aware else set()
        answers = tuple(
            self.final(
                c, incomplete_support and (not dependencies or _depends_on_gap(c, packet, dependencies)),
                c.ordinal in conflicts,
            )
            for c in packet.claims
        )
        covered = {c.part for c in answers}
        result = Reading(
            complete=True, failure=None, judgments=answers,
            uncovered=tuple(part for i, part in enumerate(packet.parts, 1) if i not in covered),
            routes=self.routes, checks=tuple(self.checks),
        )
        if history is not None:
            return TimelineReading(**result.model_dump(), history=history.history)
        return result

    def citations(self, packet: Observation, draft: Drafts) -> Observation:
        chains = {c.ordinal: c for c in self.call("passages", packet, Chains).claims}
        original = {c.ordinal: c.sources for c in draft.claims}
        bound: list[Judgment] = []
        removed: dict[int, tuple[str, ...]] = {}
        for old in packet.claims:
            n = old.ordinal
            try:
                proposal = proofs.judgment(
                    old, chains[n].evidence, packet, old.verdict, old.explanation, old.gap,
                )
            except proofs.InvalidProof as exc:
                decision = str(exc)
                proposal = None
                self.gaps.add(n)
            else:
                decision = "accepted"
            bound.append(proposal or old)
            removed[n] = tuple(s for s in original[n] if s not in bound[-1].sources)
            self.checks.append(Check(
                stage="passages", ordinal=n, before=old, decision=decision, proposal=proposal, removed=removed[n],
            ))
        packet = packet.model_copy(update={"claims": tuple(bound)})
        flagged = {c.ordinal for c in bound if proofs.flag(c, packet, removed[c.ordinal])}
        if self.mode == "draft" or not flagged:
            return packet
        reviews = {r.ordinal: r for r in self.call("review", packet, Reviews).claims}
        updated = []
        for old in bound:
            n = old.ordinal
            row = reviews[n]
            if n not in flagged and row.verdict == old.verdict and row.draft_implies in ("unclear", old.verdict):
                updated.append(old)
                continue
            try:
                proposal = proofs.review(old, row, packet, n in flagged)
            except proofs.InvalidProof as exc:
                decision = str(exc)
                proposal = None
                self.failed.add(n)
            else:
                decision = "accepted" if proposal.verdict != old.verdict else "unchanged"
                if decision == "unchanged" and row.draft_implies not in ("unclear", old.verdict):
                    self.corroboration[n] = row.draft_implies
            updated.append(proposal if decision == "accepted" and proposal else old)
            self.checks.append(Check(stage="review", ordinal=n, before=old, decision=decision, proposal=proposal))
        return packet.model_copy(update={"claims": tuple(updated)})

    def clock(self, packet: Observation) -> Observation:
        candidates = time_checks.comparisons(packet)
        if not candidates:
            return packet
        visible = tuple(pair.visible(i) for i, pair in enumerate(candidates, 1))
        response = self.call("clock", packet.model_copy(update={"candidates": visible}), Comparisons)
        updated = []
        for old in packet.claims:
            n = old.ordinal
            rows = tuple(r for r in response.choices if r.ordinal == n)
            try:
                result = time_checks.compare(old, rows, candidates, packet)
            except proofs.InvalidProof as exc:
                self.uncertain_clock.add(n)
                result = None
                decision = str(exc)
            else:
                decision = "unrelated"
                if result:
                    decision = "locked"
                    self.locked.add(n)
            updated.append(result[0] if result else old)
            self.checks.append(Check(
                stage="clock", ordinal=n, before=old, decision=decision,
                proposal=result[0] if result else None, seconds=result[1] if result else None,
            ))
        return packet.model_copy(update={"claims": tuple(updated)})

    def route(self, claim: Judgment, packet: Observation) -> Route:
        n = claim.ordinal
        missing = any(e.from_id in claim.sources and e.to_id not in claim.sources for e in packet.links)
        opposing = claim.verdict == "unresolved" or n in self.gaps or n in self.failed or n in self.corroboration
        continuity = len(claim.sources) >= 2 and (opposing or missing)
        return Route(
            ordinal=n, locked=n in self.locked, proof_gap=n in self.gaps, corroboration=self.corroboration.get(n),
            continuity=n not in self.locked and (self.mode == "all" or continuity),
            opposition=n not in self.locked and (self.mode == "all" or opposing),
        )

    def decide(self, packet: Observation) -> Observation:
        # These are siblings. Neither request nor its reuse key can depend on the other's response.
        parents = self.upstream
        paths = {}
        if any(r.continuity for r in self.routes):
            paths = {c.ordinal: c for c in self.call("continuity", packet, Lineages, parents=parents).claims}
        challenges = {}
        if any(r.opposition for r in self.routes):
            challenges = {c.ordinal: c for c in self.call("opposition", packet, Challenges, parents=parents).claims}
        updated = []
        for old, route in zip(packet.claims, self.routes, strict=True):
            n = route.ordinal
            path = challenge = None
            if route.continuity:
                try:
                    path = proofs.continuity(old, paths[n], packet)
                except proofs.InvalidProof as exc:
                    decision = str(exc)
                else:
                    decision = "accepted" if path else paths[n].result
                self.checks.append(Check(stage="continuity", ordinal=n, before=old, decision=decision, proposal=path))
            if route.opposition:
                try:
                    challenge = proofs.opposition(old, challenges[n], packet)
                except proofs.InvalidProof as exc:
                    decision = str(exc)
                else:
                    decision = "accepted"
                self.checks.append(Check(
                    stage="opposition", ordinal=n, before=old, decision=decision, proposal=challenge,
                ))
            chosen, reason = proofs.resolve(old, route, path, challenge)
            self.checks.append(Check(stage="resolution", ordinal=n, before=old, decision=reason, proposal=chosen))
            updated.append(chosen)
        return packet.model_copy(update={"claims": tuple(updated)})

    def final(self, old: Judgment, incomplete_support: bool, conflict: bool) -> Judgment:
        reason = ""
        if not old.passages:
            reason = "No verified citation chain."
        elif old.ordinal in self.uncertain_clock:
            reason = "Time roles or applicable deadlines remain unresolved."
        elif conflict:
            reason = "Conflicting verdicts on the same statement."
        elif incomplete_support:
            reason = "The packet omits required support."
        elif old.ordinal in self.corroboration and old.ordinal not in self.locked:
            disagreement = self.corroboration[old.ordinal]
            if old.verdict != disagreement and old.verdict != "unresolved":
                reason = "The verdict and its rationale remain in conflict."
        if not reason:
            return old
        result = proofs.unsupported(old, reason)
        self.checks.append(Check(stage="support", ordinal=old.ordinal, before=old, decision=reason, proposal=result))
        return result
