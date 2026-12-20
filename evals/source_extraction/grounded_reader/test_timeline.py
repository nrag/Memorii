"""Reader-specific regressions with no label or provider access."""

from __future__ import annotations

import json
from dataclasses import replace
from hashlib import sha256

import pytest

from .models import Drafts, Timeline, TimelineReading
from .reader import Reader
from .test_prompt_variants import observation
from .test_reader import NOW, SHEET, chain, claim, step
from .timeline import organize
from .transport import decode, render


def event():
    return {
        "parts": [1], "source": "s1", "quote": "El concierto será el día nueve.",
        "kind": "report", "subject": "concierto", "effective": "el día nueve",
    }


@pytest.mark.parametrize("change", [
    {"source": "elsewhere"}, {"parts": [0]}, {"parts": [2]}, {"parts": [1, 1]}, {"parts": []},
    {"quote": "El concierto sera el día nueve."}, {"effective": "November 9"},
    {"speaker": "Alba"}, {"subject": "otro"}, {"kind": "unregistered"},
])
def test_reject_unbound_cues(change):
    packet = render("timeline", observation("draft"), (), evidence_aware=True, trial="timeline")
    with pytest.raises(ValueError):
        decode(packet, json.dumps({"events": [event() | change]}).encode())


def test_timeline_is_shared_and_cannot_rewrite_metadata_or_bind_duplicates():
    packet = observation("draft")
    proposal = render("timeline", packet, (), evidence_aware=True, trial="timeline")
    assert proposal == render("timeline", packet, (), evidence_aware=True, trial="combined")
    raw = json.dumps({"events": [event()]}).encode()
    with pytest.raises(ValueError, match="Duplicate event"):
        decode(proposal, json.dumps({"events": [event(), event()]}).encode())
    row = decode(proposal, raw)
    assert isinstance(row, Timeline)
    timed = organize(packet, row)
    cue, = timed.history
    assert cue.speaker == "Alba" and cue.recorded_weekday == 4
    assert cue.effective == "el día nueve" and cue.recorded_at == packet.messages[0].retained_at
    parents = (sha256(raw).hexdigest(),)
    original = render("draft", packet, (), evidence_aware=True)
    minimal = render("draft", packet, (), evidence_aware=True, trial="minimal")
    timeline = render("draft", timed, parents, evidence_aware=True, trial="timeline")
    combined = render("draft", timed, parents, evidence_aware=True, trial="combined")
    assert original.user == minimal.user
    assert timeline.user == combined.user
    assert len({p.registration_digest for p in (original, minimal, timeline, combined)}) == 4
    for request in (original, minimal, timeline, combined):
        reply = decode(request, b'{"claims":[]}')
        assert isinstance(reply, Drafts) and not reply.claims
    for forged in (
        replace(timeline, user=timeline.user.replace("Alba", "Eve", 1)),
        replace(timeline, registration_digest=combined.registration_digest),
    ):
        with pytest.raises(ValueError):
            decode(forged, b'{"claims":[]}')
    passage_input = observation("passages")
    assert render("passages", passage_input, parents, evidence_aware=True, trial="timeline") == render(
        "passages", passage_input, parents, evidence_aware=True,
    )
    assert render("passages", passage_input, parents, evidence_aware=True, trial="minimal") == render(
        "passages", passage_input, parents, evidence_aware=True, trial="combined",
    )


def test_derived_cue_cannot_be_used_as_proof_or_enter_validation():
    calls = []

    def send(request):
        calls.append(request)
        if request.stage == "timeline":
            return json.dumps({"events": [{
                "parts": [1], "source": "c", "quote": SHEET[2].text, "kind": "report",
                "subject": "Permit Y", "effective": None,
            }]}).encode()
        if request.stage == "draft":
            return json.dumps({"claims": [claim()]}).encode()
        if request.stage == "passages":
            return json.dumps({"claims": [chain(step("c", "Thursday"))]}).encode()
        raise AssertionError(request.stage)

    result = Reader(send).read(
        messages=SHEET, reference_time=NOW, question="Which permit is in force?",
        mode="draft", evidence_aware=True, trial="combined",
    )
    assert isinstance(result, TimelineReading) and result.history[0].recorded_weekday == 4
    assert result.complete and result.judgments[0].verdict == "unresolved"
    assert [r.stage for r in calls] == ["timeline", "draft", "passages"]
    assert ["history" in json.loads(r.user) for r in calls] == [False, True, False]
    assert [len(r.upstream) for r in calls] == [0, 1, 2]


def test_timeline_failure_is_incomplete_without_draft_fallback():
    result = Reader(lambda _: b'{"events":[{"source":"x"}]}').read(
        messages=SHEET, reference_time=NOW, question="Anything?", evidence_aware=True, trial="timeline",
    )
    assert not result.complete and result.failure == "timeline_malformed" and not result.judgments


def test_locator_rejects_fabricated_or_duplicate_sources_and_off_packet_parts():
    request = render("locate", observation("draft"), (), evidence_aware=True, trial="timeline")
    record = {"parts": [1], "kind": "report", "source": "s1"}
    for records in ([record, record], [record | {"source": "missing"}], [record | {"parts": [3]}]):
        with pytest.raises(ValueError):
            decode(request, json.dumps({"records": records}).encode())
