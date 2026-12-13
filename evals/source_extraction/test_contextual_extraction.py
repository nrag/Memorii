"""Direct contextual projections with fabricated terms and no world data or provider calls."""
from dataclasses import replace
from datetime import timedelta

import pytest
from belief_worlds.contextual_extraction import _attribution, _snapshot
from memorii.core.memory_evolution.stanza_native_syntax import (
    NamedSpan,
    SyntaxSentence,
    SyntaxToken,
)
from memorii.core.semantic_ingestion.attributed_observations import (
    AttributedObservations,
    ObservationAddress,
)
from memorii.core.semantic_ingestion.belief_entity_contracts import (
    AttestedOrigin,
    ObservedActor,
    SourceEvidence,
    SourceEvidenceRole,
    SourceReference,
    SourceSpan,
    SourceSpeechAct,
    SourceStatement,
)
from memorii.core.semantic_ingestion.contextual_extraction import project_context
from memorii.core.semantic_ingestion.extraction_coverage import TypeSuggestion
from memorii.core.semantic_ingestion.relationship_candidates import prepare_catalogue
from memorii.core.semantic_ingestion.relationship_pairs import (
    eligible_subset,
    uncovered_directions,
)
from memorii.core.semantic_ingestion.relationship_prompts import (
    CatalogueMention,
    CatalogueReply,
)
from memorii.core.semantic_ingestion.stanza_candidate_extraction import (
    StanzaCandidateExtractor,
)
from test_candidate_replay import _sample
from test_relationship_occurrences import _message, _result


def _analysis(message, tokens, names=()):
    analyzer = StanzaCandidateExtractor(
        lambda text, language: (SyntaxSentence(tokens, names),), fingerprints={message.language: "a" * 64})
    return analyzer.extract(text=message.text, language=message.language)


def _project(message, result, syntax, **changes):
    options = {
        "slots": tuple((e.span.start, e.span.end) for e in result.entities), "analysis": syntax, "fingerprint": "a" * 64,
        "aliases": (), "conflicts": frozenset(), "retained": (), "prior_terms": frozenset(),
        "prior": tuple(TypeSuggestion(e.member_id, "no_prior_name") for e in result.entities),
    }
    return project_context(message, result, result, **{**options, **changes})


def test_open_descriptor_requires_independent_term_and_preserves_candidate():
    message = _message("Órbitas solares").model_copy(update={"language": "es"})
    result = prepare_catalogue(message, _result(message), (), ()).bind(CatalogueReply(mentions=[
        CatalogueMention(quote="Órbitas", occurrence=1, label="otra"),
    ])).expanded
    tokens = (SyntaxToken(1, 0, "root", "órbita", "NOUN", frozenset(), 0, 7),
              SyntaxToken(2, 1, "dep", "solar", "ADJ", frozenset(), 8, 15))
    syntax = _analysis(message, tokens)
    first = _project(message, result, syntax)
    assert first.exploratory.entities[0].proposed_type == "órbita"
    assert first.descriptors[0].offsets == ((0, 7),)
    assert first.typed == result and not first.selected
    options = {"prior_terms": frozenset({"órbita"})}
    changed = _project(message, result, syntax, **options)
    assert changed.typed == first.exploratory
    assert result.entities[0].proposed_type == "otra"
    assert changed.typed.entities[0].evidence == result.entities[0].evidence
    assert not _project(message, result, syntax, conflicts={result.entities[0].member_id}, **options).selected
    assert not _project(message, result, syntax, aliases=result.entities, **options).selected
    assert not _project(message, result, _analysis(message, tokens, (NamedSpan(0, 7, "S"),))).descriptors
    for stale in (replace(syntax, language="en"), replace(syntax, analyzer_fingerprint="b" * 64),
                  replace(syntax, source_digest="b" * 64)):
        with pytest.raises(ValueError, match="Unbound"):
            _project(message, result, stale)
    with pytest.raises(ValueError, match="different member"):
        _project(message, result, syntax, prior=(TypeSuggestion("x", "no_prior_name"),))


def test_sparse_filter_matches_reference_and_never_reopens_an_existing_direction():
    message, result = _sample("arco")
    slots = ((0, 3), (15, 18), (4, 8), (4, 8), (-1, 0))
    candidates = tuple((i, j) for i in range(1, 6) for j in range(i + 1, 6))
    assert eligible_subset(message, result, slots, candidates) == set(uncovered_directions(message, result, slots))
    assert eligible_subset(message, result, slots, candidates) == {(2, 1)}
    syntax = _analysis(message, ())
    agenda = _project(message, result, syntax, slots=slots).agenda
    assert agenda.pages() == (((1, 2),),)
    assert agenda.directions == {(2, 1)}
    with pytest.raises(ValueError, match="limit"):
        _project(message, result, syntax, slots=slots * 13)


def test_sparse_schedule_is_bounded_on_repeated_occurrences_and_has_a_stable_prefix():
    message = _message(" ".join(["faro"] * 64)).model_copy(update={"language": "es"})
    result = _result(message)
    slots = tuple((i * 5, i * 5 + 4) for i in range(64))
    syntax = _analysis(message, ())
    agenda = _project(message, result, syntax, slots=slots).agenda
    assert agenda == _project(message, result, syntax, slots=slots).agenda
    assert len(agenda.pages()) == 8 and all(len(p) == 16 for p in agenda.pages())
    assert len(set(agenda.pairs)) == 128 and len(agenda.directions) == 256
    assert agenda.considered < 64 * 63 // 2
    assert (1, 64) in agenda.pairs[:agenda.compact_count]


def test_prior_vocabulary_obeys_scope_language_time_and_sibling_isolation():
    message, candidate = _sample("start")
    graph = AttributedObservations(message.scope, lambda _: True)
    future, _ = _sample("next")
    future = future.model_copy(update={"observed_at": future.observed_at + timedelta(days=1)})
    branch = graph.fork()
    branch.advance(message, candidate, retained=())
    assert "nube_verde" in branch.type_terms(future)
    assert not graph.type_terms(future) and not branch.type_terms(message)
    assert not branch.type_terms(future.model_copy(update={"language": "fr"}))
    with pytest.raises(PermissionError):
        branch.type_terms(future.model_copy(update={"scope": "elsewhere"}))
    with pytest.raises(ValueError, match="future"):
        branch.type_terms(future.model_copy(update={"observed_at": message.observed_at - timedelta(days=1)}))


def test_expansion_reaches_central_participant_in_separate_sentence():
    message = _message("a b c d e f g h i j").model_copy(update={"language": "es"})
    tokens = tuple(SyntaxToken(i + 1, i, "dep", w, "X", frozenset(), 2 * i, 2 * i + 1)
                   for i, w in enumerate(message.text.split()))
    # Each clause is a dependency chain. A distant root can be reached in the second pass.
    sentences = (SyntaxSentence(tokens[:8], ()), SyntaxSentence((replace(tokens[8], head=0), tokens[9]), ()))
    syntax = StanzaCandidateExtractor(
        lambda text, language: sentences, fingerprints={"es": "a" * 64}).extract(text=message.text, language="es")
    slots = tuple((t.start, t.end) for t in tokens)
    agenda = _project(message, _result(message), syntax, slots=slots).agenda
    assert (3, 9) in agenda.pairs[agenda.compact_count:]
    assert (5, 9) in agenda.pairs[agenda.compact_count:]


def _observation(key, speaker, *, modality: SourceSpeechAct = "asserted", origin=None, later=False):
    text = "Echo CX-12."
    message = _message(text).model_copy(update={
        "source_id": key, "actor_id": speaker, "source_class": "notes", "language": "en",
        "origin": AttestedOrigin(origin_id=origin or key, occurrence_id=key, actor_id=speaker, source_class="notes"),
    })
    span = SourceSpan(start=5, end=10, quote="CX-12")
    statement = SourceStatement(
        kind="signature_status", actor=ObservedActor(scope=message.scope, issuer_namespace="lab", actor_id=speaker),
        card_key=span.quote, modality=modality, polarity="negative" if modality == "denied" else "positive",
        effective_at=message.observed_at + timedelta(seconds=int(later)),
    )
    evidence = SourceEvidence(
        occurrence_id="same-local-id", source=SourceReference.from_message(message), origin=message.origin,
        spans=(span,), roles=(SourceEvidenceRole(role="card_key", span=span),), statement=statement,
    )
    return message, _result(message).model_copy(update={"source_evidence": (evidence,)}), evidence


def _advance(graph, key, speaker, **options):
    message, control, evidence = _observation(key, speaker, **options)
    graph.advance(message, control, retained=(evidence,))
    return evidence


def test_scoped_attribution_preserves_disagreement_repetition_and_isolated_branches():
    allowed = set("abcdefghijk")
    history = AttributedObservations("private-scope", lambda s: s.source_id in allowed)
    first = _advance(history, "a", "Ada")
    _advance(history, "b", "Ada")
    _advance(history, "c", "Bea", later=True)
    with pytest.raises(ValueError, match="origin"):
        _advance(history, "d", "Bea", origin="a")
    assert first.statement is not None
    assert history.lookup(value="CX") == ()
    assert len(history.lookup(kind="signature_status", role="card_key", value="CX-12")) == 3
    assert not history.lookup(role="other", value="CX-12")
    assert not history.lookup(kind="other")
    address = ObservationAddress(first.source, first.occurrence_id)
    assert history.lookup(address=address)[0].confidence == "single_source"
    assert len(history.lookup(actor=first.statement.actor)) == 2
    left, right = history.fork(), history.fork()
    second = _advance(left, "e", "Bea")
    answer, = left.lookup(address=address)
    assert answer.confidence == "corroborated"
    assert answer.agreement == (ObservationAddress(second.source, second.occurrence_id),)
    _advance(left, "f", "Cia", modality="denied")
    assert left.lookup(address=address)[0].confidence == "contested"
    denial = left.lookup()[-1].observation.statement
    assert denial is not None and denial.polarity == "negative"
    assert history.lookup(address=address)[0].confidence == "single_source"
    for key, modality in zip("ghi", ("questioned", "conditional", "tentative"), strict=True):
        _advance(right, key, "Bea", modality=modality)
    assert [r.confidence for r in right.lookup(value="CX-12")][-3:] == [
        "non_assertion", "non_assertion", "tentative",
    ]
    assert not right.review() and len(right.lookup()) == len(history.lookup()) + 3
    with pytest.raises(PermissionError):
        history.lookup(actor=first.statement.actor.model_copy(update={"scope": "outside"}))
    allowed.remove("e")
    with pytest.raises(PermissionError):
        left.lookup(address=address)
    with pytest.raises(PermissionError):
        left.fork()
    assert len(history.lookup()) == 3


def test_unknown_edited_or_relayed_evidence_is_never_attributed():
    graph = AttributedObservations("private-scope", lambda _: True)
    message, control, e = _observation("first", "A")
    for rows in ((e, e), (e.model_copy(update={"occurrence_id": "changed"}),)):
        with pytest.raises(ValueError):
            graph.advance(message, control, retained=rows)
    assert message.origin is not None
    relayed = message.model_copy(update={"origin": message.origin.model_copy(update={"occurrence_id": "prior"})})
    with pytest.raises(ValueError):
        graph.advance(relayed, control, retained=(e,))
    assert not graph.lookup()
    graph.advance(message, control, retained=())
    assert not graph.lookup()
    with pytest.raises(ValueError, match="Duplicate"):
        graph.advance(message, control, retained=(e,))
    source, proposal = _sample("other")
    graph.advance(source, proposal, retained=())
    assert not graph.lookup() and len(graph.review()) == 1


def test_attribution_reports_access_separately_from_verification():
    graph = AttributedObservations("private-scope", lambda _: True)
    evidence = _advance(graph, "one", "Ada")
    cuts = {"opening": _snapshot(graph)}
    component = {"evidence": {"source": "one", "occurrence_id": evidence.occurrence_id, "status": "matched"}}
    row = {"resolved_components": [component], "gap": "unknown", "key": ["x"], "section": "n",
           "required_withholding": True, "verdict": "missing"}
    audit = {"observations": [{"phase": "opening", "delivery": "one", "retained": True,
                               "trace_occurrence": True, "occurrence": evidence.model_dump(mode="json")}],
             "attribution": {"rows": [row]}}
    output = _attribution(cuts, audit)
    assert output["withheld_with_readable_components"] == 1
    assert output["evidence_only"][0]["verdict"] == "missing"
    audit["observations"][0]["retained"] = False
    with pytest.raises(ValueError, match="differs"):
        _attribution(cuts, audit)
