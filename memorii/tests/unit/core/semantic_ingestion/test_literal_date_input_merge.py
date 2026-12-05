"""Selected date evidence augments, rather than replaces, graph inputs."""

import pytest
from memorii.core.semantic_ingestion.bootstrap_graph_builtin import _merge_literal_date_inputs
from memorii.core.semantic_ingestion.contracts import (
    BootstrapNativeOperationReductionInputV3,
    BootstrapNativePlanningConstructionAuthorityV3,
)


def test_date_inputs_preserve_other_operations_and_reject_foreign_replacements():
    base = BootstrapNativeOperationReductionInputV3.model_construct(
        operation_id="a" * 64, source_id="source", planning_construction_authority=None, input_digest="b" * 64,
    )
    unrelated = BootstrapNativeOperationReductionInputV3.model_construct(
        operation_id="c" * 64, source_id="source", planning_construction_authority=None, input_digest="d" * 64,
    )
    selected = base.model_copy(update={
        "planning_construction_authority": BootstrapNativePlanningConstructionAuthorityV3.model_construct(),
        "input_digest": "e" * 64,
    })
    assert _merge_literal_date_inputs((base, unrelated), (selected,)) == (selected, unrelated)
    with pytest.raises(ValueError, match="conflicts"):
        _merge_literal_date_inputs((base, unrelated), (selected.model_copy(update={"source_id": "other"}),))
    with pytest.raises(ValueError, match="conflicts"):
        _merge_literal_date_inputs((unrelated,), (selected,))
