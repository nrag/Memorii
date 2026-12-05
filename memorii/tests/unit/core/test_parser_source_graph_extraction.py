from memorii.core.memory_evolution import SourceObservation, extract_parser_source_graph
from memorii.core.memory_evolution.source_graph_parser import NamedSpan, SyntaxSentence, SyntaxToken
from memorii.domain.enums import SourceType


def _observation(text: str, language: str = "en") -> SourceObservation:
    return SourceObservation(source_id="note", source_type=SourceType.USER, text=text, language=language)


def _owner_syntax(text: str, tokens: list[tuple[int, str, str, str]]) -> SyntaxSentence:
    words = []
    position = 0
    for index, (token, (head, relation, lemma, upos)) in enumerate(zip(text.split(), tokens, strict=True), 1):
        start = text.index(token, position)
        position = start + len(token)
        words.append(SyntaxToken(index, head, relation, lemma, upos, frozenset(), start, position))
    return SyntaxSentence(tuple(words), (NamedSpan(words[1].start, words[1].end, "PERSON"),))


def test_ownership_proposal_uses_named_spans_and_source_direction() -> None:
    text = "Eden Sol owns Frostwood project"
    sentence = _owner_syntax(text, [
        (3, "nsubj", "eden", "PROPN"), (1, "flat", "sol", "PROPN"),
        (0, "root", "own", "VERB"), (5, "compound", "frostwood", "PROPN"),
        (3, "obj", "project", "NOUN"),
    ])
    result = extract_parser_source_graph(_observation(text), lambda *_: [sentence])
    owners = result.relationships
    nodes = {node.id: node for node in result.entities}
    assert len(owners) == 1
    assert owners[0].predicate == "owner"
    assert nodes[owners[0].subject_id].mention.text == "Frostwood"
    assert nodes[owners[0].object_id].mention.text == "Eden Sol"
    assert owners[0].evidence.text == text


def test_negated_ownership_keeps_mentions_without_an_affirmative_edge() -> None:
    text = "Eden Sol never owns Frostwood project"
    sentence = _owner_syntax(text, [
        (4, "nsubj", "eden", "PROPN"), (1, "flat", "sol", "PROPN"),
        (4, "advmod", "never", "ADV"), (0, "root", "own", "VERB"),
        (6, "compound", "frostwood", "PROPN"), (4, "obj", "project", "NOUN"),
    ])
    result = extract_parser_source_graph(_observation(text), lambda *_: [sentence])
    assert [node.mention.text for node in result.entities] == ["Eden Sol", "Frostwood"]
    assert result.relationships == ()


def test_ownership_does_not_reverse_the_parsed_subject_and_object() -> None:
    text = "Frostwood project owns Eden Sol"
    parsed = _owner_syntax(text, [
        (2, "compound", "frostwood", "PROPN"), (3, "nsubj", "project", "NOUN"),
        (0, "root", "own", "VERB"), (3, "obj", "eden", "PROPN"),
        (4, "flat", "sol", "PROPN"),
    ])
    sentence = SyntaxSentence(parsed.tokens, (NamedSpan(23, 31, "PERSON"),))
    result = extract_parser_source_graph(_observation(text), lambda *_: [sentence])
    assert [node.mention.text for node in result.entities] == ["Frostwood", "Eden Sol"]
    assert result.relationships == ()


def test_unsupported_language_does_not_load_or_invoke_analyzer() -> None:
    def unexpected(*_):
        raise AssertionError("Invoked an unconfigured analyzer")

    assert extract_parser_source_graph(_observation("Un projet", "fr"), unexpected).status == "unsupported_language"
