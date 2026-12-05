"""Source-only name expansion is unique, local and non-overlapping."""
import pytest

from memorii.core.semantic_ingestion.source_name_refinement import _unique_expansion


@pytest.mark.parametrize(("candidates", "forbidden", "expected"), [
    (((10, 22),), (), (10, 22)),
    (((10, 15),), (), None),
    (((0, 5),), (), None),
    (((10, 22), (10, 24)), (), None),
    (((10, 22), (10, 28)), (), (10, 22)),
    (((10, 22),), ((20, 25),), None),
    (((5, 22),), (), None),
])
def test_expansion_requires_one_contained_non_overlapping_source_span(candidates, forbidden, expected):
    assert _unique_expansion(original=(10, 15), context=(10, 25), candidates=candidates,
                             forbidden=forbidden) == expected
