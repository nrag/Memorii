from datetime import UTC, datetime

from memorii.core.retrieval.message_records import MentionProposal, Message, PairProposal, qualify_proposals


def test_qualification_preserves_valid_siblings_and_utf8_offsets():
    now = datetime.now(UTC)
    prior = Message("prior", "earlier", now)
    current = Message("current", "café repeated repeated", now)
    row = qualify_proposals(
        current, (prior,),
        (
            PairProposal("café", "question", "answer", ("prior",)),
            PairProposal("repeated", "question", "answer", ()),
            PairProposal("café", "question", "answer", ("prior", "prior")),
            PairProposal("café", "question", "answer", ("unknown",)),
            PairProposal("café", " ", "answer", ()),
            PairProposal("café", "question", "answer", ("",)),
        ),
        (
            MentionProposal("café", "place", 90),
            MentionProposal("café", " ", 90),
            MentionProposal("café", "place", True),
            MentionProposal("café", "place", 101),
        ),
        "population",
    )
    assert row.rejection_count == 8
    assert len(row.pairs) == len(row.mentions) == 1
    assert row.pairs[0].occurrence.matches(current.text.encode())
    assert row.pairs[0].occurrence.end == len("café".encode())
    assert row.pairs[0].prior_versions == (prior.version,)
    assert row.context_versions == (prior.version,)
