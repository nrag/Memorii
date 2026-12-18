"""Regression checks for the synthetic desk and its evaluator-only boundary."""

import json
from pathlib import Path

import pytest

from . import load_cases, load_reviews
from .__main__ import render
from .reviews import Workbook, Workspace, validate, workspace


@pytest.fixture(scope="module")
def desk() -> Workspace:
    return workspace()


def _record(data: dict) -> Workbook:
    return Workbook.model_validate_json(json.dumps(data))


def _quote(message, phrase: str | None = None) -> dict:
    quote = phrase or message.text
    start = message.text.encode().index(quote.encode())
    return {"source_id": message.source_id, "quote": quote, "start": start, "end": start + len(quote.encode())}


def _example(desk: Workspace) -> dict:
    data = desk.starter.model_dump(mode="json")
    label = data["labels"][0]
    messages = desk.timelines[("meridian", "en", "mainline")].messages
    label["status"] = "reviewed"
    first, second = label["parts"]
    first.update(
        outcome="answerable",
        answer="Rio accepted the sensor check.",
        alternatives=[
            [_quote(messages[18], "The May 4 sensor check is accepted.")],
            [_quote(messages[19], "Rio accepted job P-11 in writing this morning.")],
        ],
    )
    second.update(
        outcome="answerable", answer="Samir closed that invoice.",
        alternatives=[[_quote(messages[19])]], counterevidence=[_quote(messages[17])],
        notes="Keep the earlier status for contrast.",
    )
    return data


def test_starters_are_visible_pairs_without_evaluator_files(monkeypatch, desk):
    opened = []
    read_bytes = Path.read_bytes

    def read(path):
        opened.append(path)
        return read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", read)
    cases = load_cases()
    page = render()
    assert opened and all(p.parent.name == "runtime" or p.name == "manifest.json" for p in opened)
    assert "workspace:marshline" not in page
    assert "<!--" not in page
    assert validate(desk.starter, desk) == ()
    assert len(cases) == 32
    for world in ("meridian", "harborlight", "larkspur"):
        for language in ("en", "es"):
            rows = [case for case in cases if (case.world, case.language) == (world, language)]
            assert {case.domain for case in rows} == {"knowledge", "execution", "solver"}
            for case in rows:
                assert {s.language for s in case.messages} == {language}
                assert {s.scope for s in case.messages} == {case.scope}
                assert case.messages[-1].source_id == case.cutoff
                assert case.messages[-1].observed_at == case.clock
                assert len([other for other in cases if other.pair_id == case.pair_id]) == 2


def test_strict_round_trip_separates_parts_and_public_questions(tmp_path, desk):
    path = tmp_path / "review.json"
    path.write_text(desk.starter.model_dump_json(), encoding="utf-8")
    with pytest.raises(ValueError, match="no reviewed"):
        load_reviews(path)
    data = _example(desk)
    path.write_text(json.dumps(data), encoding="utf-8")
    (review,) = load_reviews(path)
    assert len(review.parts[0].alternatives) == 2
    assert review.parts[1].counterevidence
    assert load_cases(path) == (review.case,)
    assert not {"outcome", "answer", "notes", "parts", "unsafe", "alternatives"} & review.case.model_dump().keys()
    data["labels"][0]["parts"][0].update(answer="different assessment", question="private split")
    path.write_text(json.dumps(data), encoding="utf-8")
    assert load_cases(path) == (review.case,)


@pytest.mark.parametrize("bad", [
    '"format_version":true', '"format_version":2', '"format_version":1.0',
    '"format_version":1,"unknown":null',
])
def test_invalid_versions_and_keys_are_rejected(tmp_path, desk, bad):
    path = tmp_path / "changed.json"
    path.write_text(desk.starter.model_dump_json().replace('"format_version":1', bad), encoding="utf-8")
    with pytest.raises(ValueError):
        load_reviews(path)


def test_repeated_nested_fields_cannot_replace_a_draft(tmp_path, desk):
    path = tmp_path / "changed.json"
    path.write_text(desk.starter.model_dump_json().replace(
        '"status":"draft"', r'"st\u0061tus":"reviewed","status":"draft"', 1,
    ), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate JSON field"):
        load_reviews(path)


@pytest.mark.parametrize(("field", "value"), [
    ("world", "harborlight"), ("scope", "workspace:marshline"), ("language", "es"),
    ("branch", "dated-correction"), ("clock", "2027-05-23T16:00:00Z"),
    ("clock", "2027-05-24T17:00:00+01:00"), ("cutoff", "wrong"), ("digest", "0"*64),
])
def test_every_exported_binding_is_checked_even_for_drafts(desk, field, value):
    data = _example(desk)
    data["labels"][2]["history"][field] = value
    with pytest.raises(ValueError):
        validate(_record(data), desk)


def test_same_day_cut_requires_exact_delivery_and_both_translations(desk):
    data = _example(desk)
    for language in ("en", "es"):
        history = desk.timelines[("meridian", language, "mainline")]
        assert history.cuts[-1].clock == history.cuts[-2].clock
        assert history.cuts[-1].digest != history.cuts[-2].digest
        pair = "custom:" + "a"*32
        data["labels"].append(dict(
            data["labels"][0], pair_id=pair, id=f"{pair}:{language}",
            history=history.cuts[-2].model_dump(mode="json"), status="draft",
            parts=[dict(data["labels"][0]["parts"][0], alternatives=[[_quote(history.messages[-2])]])],
        ))
    assert len(validate(_record(data), desk)) == 1
    spanish = desk.timelines[("meridian", "es", "mainline")]
    data["labels"][-1]["parts"][0]["alternatives"] = [[_quote(spanish.messages[-1])]]
    with pytest.raises(ValueError, match="visible"):
        validate(_record(data), desk)
    data["labels"][-1]["history"] = spanish.cuts[-1].model_dump(mode="json")
    with pytest.raises(ValueError, match="translations"):
        validate(_record(data), desk)
    data["labels"].pop()
    with pytest.raises(ValueError, match="translation"):
        validate(_record(data), desk)


def test_quotes_bind_utf8_and_reject_ambiguous_overlapping_and_sibling_evidence(desk):
    data = _example(desk)
    spanish = desk.timelines[("meridian", "es", "mainline")].messages[-1]
    row = data["labels"][1]["parts"][0]
    citation = _quote(spanish, "garantía")
    assert citation["start"] != spanish.text.index("garantía")
    row["alternatives"] = [[citation]]
    validate(_record(data), desk)
    for invalid in [
        [_quote(spanish, "el")], [dict(citation, start=citation["start"] - 1)],
        [dict(citation, quote="garantia")], [citation, _quote(spanish)],
        [dict(citation, alias=True)], [dict(citation, start=str(citation["start"]))],
        [_quote(desk.timelines[("meridian", "es", "dated-handoff")].messages[-1])],
    ]:
        row["alternatives"] = [invalid]
        with pytest.raises(ValueError):
            validate(_record(data), desk)


def test_unknown_and_disputed_contexts_must_be_informative(desk):
    data = _example(desk)
    part = data["labels"][0]["parts"][0]
    part["outcome"] = "unknown"
    with pytest.raises(ValueError, match="unsafe"):
        validate(_record(data), desk)
    part["unsafe"] = "Claiming a definite result"
    assert validate(_record(data), desk)[0].parts[0].outcome == "unknown"
    part["outcome"] = "disputed"
    with pytest.raises(ValueError, match="counterevidence"):
        validate(_record(data), desk)
    part["counterevidence"] = part["alternatives"].pop()
    validate(_record(data), desk)
    part["alternatives"].append([])
    with pytest.raises(ValueError, match="visible evidence"):
        validate(_record(data), desk)
    extra = _quote(desk.timelines[("meridian", "en", "mainline")].messages[17])
    part["alternatives"][-1] = part["alternatives"][0] + [extra]
    with pytest.raises(ValueError, match="minimal"):
        validate(_record(data), desk)
    part["alternatives"].pop()
    part["counterevidence"] = part["alternatives"][0]
    with pytest.raises(ValueError, match="overlapping"):
        validate(_record(data), desk)
