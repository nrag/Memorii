"""Deterministic checks for the experimental, non-production route."""

from dataclasses import replace
from hashlib import sha256

import pytest
from stanza_language_route_experiment import (
    RouteInput,
    _synthetic_binding,
    route_segment,
)

from memorii.core.semantic_ingestion.contracts import LanguageCandidate

_MODEL = "a" * 64
_POLICY = "b" * 64


def candidate(language: str, probability: int, *, model: str = _MODEL) -> LanguageCandidate:
    return LanguageCandidate(language=language, probability_ppm=probability, model_fingerprint=model)


def route(source: RouteInput, candidates: tuple[LanguageCandidate, ...], **overrides):
    values = {
        "source": source,
        "candidates": candidates,
        "resources": {tag: _synthetic_binding(tag) for tag in ("en", "es", "fr", "de-CH")},
        "policy_fingerprint": _POLICY,
        "router_fingerprint": _MODEL,
        "minimum_probability_ppm": 900_000,
        "minimum_margin_ppm": 200_000,
        "code_switch_status": "clear",
    }
    return route_segment(**(values | overrides))


@pytest.mark.parametrize("tag", ["en", "es", "fr", "de-CH"])
def test_any_installed_pack_can_be_selected_without_language_specific_code(tag: str) -> None:
    selected = route(RouteInput("source", "Evidence", 0, 8), (candidate(tag, 980_000),))
    assert selected.decision == "selected"
    assert selected.selected_language == tag
    assert selected.resource_binding == _synthetic_binding(tag)


def test_each_child_of_a_mixed_language_source_keeps_exact_source_binding() -> None:
    text = "English. Español."
    first = route(RouteInput("source", text, 0, 8), (candidate("en", 980_000),))
    second = route(RouteInput("source", text, 9, len(text)), (candidate("es", 980_000),))
    assert first.source_digest == second.source_digest == sha256(text.encode()).hexdigest()
    assert first.segment_text_content_digest == sha256(b"English.").hexdigest()
    assert second.segment_text_content_digest == sha256("Español.".encode()).hexdigest()
    assert first.segment_id != second.segment_id
    assert (first.selected_language, second.selected_language) == ("en", "es")


@pytest.mark.parametrize(
    ("candidates", "overrides", "expected"),
    [
        ((candidate("fr", 980_000),), {"resources": {}}, "missing_resource"),
        ((candidate("en", 700_000),), {}, "uncertain"),
        ((candidate("en", 500_000), candidate("es", 490_000)),
         {"minimum_probability_ppm": 400_000}, "uncertain"),
        ((candidate("fr", 980_000),), {"code_switch_status": "mixed"}, "unresolved_code_switch"),
        ((candidate("fr", 980_000),), {"code_switch_status": "unknown"}, "unresolved_code_switch"),
    ],
)
def test_missing_resources_and_uncertain_evidence_do_not_select(candidates, overrides, expected) -> None:
    result = route(RouteInput("source", "Evidence", 0, 8), candidates, **overrides)
    assert result.decision == expected
    assert result.selected_language is None
    assert result.resource_binding is None


def test_authenticated_language_conflict_does_not_select() -> None:
    source = RouteInput("source", "Evidence", 0, 8, declared_language="es")
    result = route(source, (candidate("en", 980_000),))
    assert result.decision == "conflict"
    assert result.resource_binding is None


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [(900_000, 100_000, "selected"), (899_999, 100_000, "uncertain")],
)
def test_probability_threshold_includes_the_exact_boundary(first, second, expected) -> None:
    result = route(RouteInput("source", "Evidence", 0, 8), (candidate("en", first), candidate("es", second)))
    assert result.decision == expected


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [(600_000, 400_000, "selected"), (599_999, 400_000, "uncertain")],
)
def test_margin_threshold_includes_the_exact_boundary(first, second, expected) -> None:
    result = route(
        RouteInput("source", "Evidence", 0, 8), (candidate("en", first), candidate("es", second)),
        minimum_probability_ppm=500_000,
    )
    assert result.decision == expected


def test_route_digest_is_deterministic_and_changes_with_source_or_model() -> None:
    source = RouteInput("source", "Evidence", 0, 8)
    original = route(source, (candidate("en", 980_000),))
    assert original == route(source, (candidate("en", 980_000),))
    changed = route(replace(source, source_text="Evidence!", end=9), (candidate("en", 980_000),))
    assert original.route_digest != changed.route_digest
    changed_model = "c" * 64
    rerouted = route(source, (candidate("en", 980_000, model=changed_model),), router_fingerprint=changed_model)
    assert original.route_digest != rerouted.route_digest


@pytest.mark.parametrize("bad", [(-1, 1), (0, 0), (0, 10)])
def test_invalid_child_bounds_rejected(bad) -> None:
    with pytest.raises(ValueError, match="invalid experimental route input"):
        route(RouteInput("source", "Evidence", *bad), (candidate("en", 980_000),))


def test_duplicate_candidates_and_foreign_model_are_rejected() -> None:
    source = RouteInput("source", "Evidence", 0, 8)
    with pytest.raises(ValueError, match="invalid experimental route input"):
        route(source, (candidate("en", 500_000), candidate("en", 400_000)))
    with pytest.raises(ValueError, match="invalid experimental route input"):
        route(source, (candidate("en", 980_000, model="c" * 64),))
