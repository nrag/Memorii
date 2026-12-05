"""The model-source graph authority never masquerades as a V1 source."""

import pytest
from memorii.core.semantic_ingestion.contracts import CANONICAL_INGESTION_EXECUTION_GRAPH
from memorii.core.semantic_ingestion.model_graph_authority import ModelGraphPreparedSourceAuthority
from tests.unit.core.semantic_ingestion.test_model_prepared_source import _source


def test_model_graph_terminal_retains_the_actual_source_policy_and_detects_substitution():
    legacy, model_source = _source()
    authority = ModelGraphPreparedSourceAuthority.create(
        prepared_source=model_source, execution_graph=CANONICAL_INGESTION_EXECUTION_GRAPH,
    )
    reloaded = ModelGraphPreparedSourceAuthority.model_validate(authority.model_dump(mode="python"))
    assert reloaded == authority and reloaded.prepared_source == model_source
    assert reloaded.prepared_source.preparation_policy == model_source.preparation_policy
    with pytest.raises(ValueError):
        ModelGraphPreparedSourceAuthority.model_validate({
            **authority.model_dump(mode="python"), "prepared_source": legacy.model_dump(mode="python"),
        })
    with pytest.raises(ValueError):
        ModelGraphPreparedSourceAuthority.model_validate({
            **authority.model_dump(mode="python"), "terminal_authority_digest": "0" * 64,
        })
