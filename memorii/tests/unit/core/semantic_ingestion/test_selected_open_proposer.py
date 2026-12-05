"""The selected source-date proposer retains the ordinary model binding."""

from types import SimpleNamespace

from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import _open_graph_proposer_matches_selection


def test_selected_date_proposer_and_default_are_distinct_and_model_bound():
    base = SimpleNamespace(component_fingerprint="a" * 64, model_release_sha256="b" * 64)
    date = SimpleNamespace(component_fingerprint="c" * 64)
    proposer = SimpleNamespace(runtime_fingerprint=base.component_fingerprint,
                               model_artifact_fingerprint=base.model_release_sha256)
    request = SimpleNamespace(proposer_manifest=proposer)
    assert _open_graph_proposer_matches_selection(request, base, None)
    assert not _open_graph_proposer_matches_selection(request, base, date)
    proposer.runtime_fingerprint = date.component_fingerprint
    assert _open_graph_proposer_matches_selection(request, base, date)
    assert not _open_graph_proposer_matches_selection(request, base, None)
    proposer.model_artifact_fingerprint = "d" * 64
    assert not _open_graph_proposer_matches_selection(request, base, date)
