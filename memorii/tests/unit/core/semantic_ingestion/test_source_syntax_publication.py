"""Selected syntax retains source spans without turning them into facts."""

import pytest
from memorii.core.semantic_ingestion.source_syntax_observation import SourceSyntaxPackV1, observe_source_syntax
from memorii.core.semantic_ingestion.source_syntax_publication import (
    SourceObservedSyntaxV1,
    SourceSyntaxOverlayV1,
    SourceSyntaxPublicationV1,
    decode_syntax_publication,
    encode_syntax_publication,
)
from memorii.core.semantic_ingestion.source_syntax_read import SourceSyntaxView, read_source_syntax
from tests.unit.core.semantic_ingestion.test_source_event_state_publication import retained as retained
from tests.unit.core.semantic_ingestion.test_source_mention_publication import (
    mention_publication as mention_publication,
)
from tests.unit.core.semantic_ingestion.test_source_syntax_observation import _case


def test_source_syntax_record_binds_pack_selected_analyzers_and_fence():
    source, bundle, selection, pack = _case()
    observed = observe_source_syntax(source=source, bundle=bundle, selection=selection, pack=pack).observations[0]
    record = SourceObservedSyntaxV1.for_observation(operation_fence_digest="a" * 64, selection=selection,
        bundle=bundle, pack=pack, observation=observed)
    assert record.observation.quote == "The audit report"
    assert not hasattr(record.observation, "event_state")
    with pytest.raises(ValueError):
        SourceObservedSyntaxV1.model_validate({**record.model_dump(mode="python"), "coordinate": "0" * 64})
    with pytest.raises(ValueError):
        SourceSyntaxView(source_id=source.source_id, source_digest=source.source_digest, coordinate="a" * 64,
            quote="Lina", start=0, end=3, evidence_kind="shared_token")


@pytest.fixture
def syntax_publication(mention_publication):
    request, source, retained_record, mention_overlay, _publication, journal = mention_publication
    mention, = mention_overlay.mentions
    pack = SourceSyntaxPackV1.create(language="en", stanza_phrase_head_upos=(), spacy_phrase_head_upos=(),
                                      stanza_subtree_relations=(), shared_token_upos=("PROPN",))
    result = observe_source_syntax(source=source, bundle=mention.bundle, selection=mention.selection, pack=pack)
    observation = next(item for item in result.observations if item.quote == "Lina")
    record = SourceObservedSyntaxV1.for_observation(operation_fence_digest=request.bootstrap_recovery_key.operation_fence_digest,
        selection=mention.selection, bundle=mention.bundle, pack=pack, observation=observation)
    overlay = SourceSyntaxOverlayV1.create(capability_digest="e" * 64,
        mention_capability_digest=mention_overlay.capability_digest, core=request.normalization_request_core,
        journal=journal, observations=(record,))
    publication = SourceSyntaxPublicationV1.for_request(request=request, overlay=overlay)
    return request, source, retained_record, overlay, publication, journal


def test_syntax_publication_roundtrips_with_selected_request_and_journal(syntax_publication):
    request, source, retained_record, overlay, publication, journal = syntax_publication
    assert decode_syntax_publication(encode_syntax_publication(publication)) == publication
    args = dict(publication=publication, request=request, retained_source=source, retained_source_record=retained_record,
                rederive=lambda **_: overlay, authorize=lambda *_: True, is_current=lambda: True)
    result = read_source_syntax(**args)
    assert result.status == "ok" and result.observations[0].quote == "Lina"
    assert result.observations[0].semantic_status == "unverified"
    decisions = iter((True, False))
    assert read_source_syntax(**{**args, "authorize": lambda *_: next(decisions)}).status == "unavailable"
    with pytest.raises(ValueError):
        SourceSyntaxOverlayV1.create(capability_digest=overlay.capability_digest,
            mention_capability_digest=overlay.mention_capability_digest, core=overlay.core,
            journal=journal.model_copy(update={"request_digest": "0" * 64}), observations=overlay.observations)
    foreign_fence = publication.operation_fence_binding.model_copy(update={"source_id": "foreign-source"})
    foreign_request = publication.request.model_copy(update={"operation_fence_binding": foreign_fence})
    foreign_publication = publication.model_copy(update={"request": foreign_request, "operation_fence_binding": foreign_fence})
    with pytest.raises(ValueError, match="request is substituted"):
        foreign_publication._binding()
