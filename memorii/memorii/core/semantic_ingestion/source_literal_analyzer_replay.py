"""Join retained analyzer payloads to their independently replayed analyses."""

from memorii.core.semantic_ingestion.contracts import (
    BootstrapAnalysisLaneResultV3,
    BootstrapSpacyLanePayloadV3,
    BootstrapStanzaLanePayloadV3,
    LinguisticAnalysis,
)


def retained_literal_analyzer_analyses(
    lanes: tuple[BootstrapAnalysisLaneResultV3, ...],
) -> dict[tuple[str, str], LinguisticAnalysis]:
    """Return typed analysis bodies, rejecting duplicate or mismatched lanes."""
    result: dict[tuple[str, str], LinguisticAnalysis] = {}
    for row in lanes:
        if row.lane not in {"stanza", "spacy"}:
            continue
        payload = row.lane_payload
        if ((row.lane == "stanza" and not isinstance(payload, BootstrapStanzaLanePayloadV3))
                or (row.lane == "spacy" and not isinstance(payload, BootstrapSpacyLanePayloadV3))):
            raise ValueError("retained analyzer lane payload has the wrong type")
        assert isinstance(payload, BootstrapStanzaLanePayloadV3 | BootstrapSpacyLanePayloadV3)
        key = (row.segment_id, row.lane)
        if key in result or payload.analyzer_fingerprint != payload.analysis.analyzer_fingerprint:
            raise ValueError("retained analyzer lane is repeated or substituted")
        result[key] = payload.analysis
    return result
