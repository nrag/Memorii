"""Luna-first candidate routing reuses durable dispatch permits."""

from dataclasses import replace
from hashlib import sha256

from memorii.core.memory_evolution.source_graph_parser import NamedSpan, SyntaxSentence, SyntaxToken
from memorii.core.semantic_ingestion.contracts import (
    ProviderEntityObject,
    ProviderFact,
    ProviderMention,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.luna_project_assertion_transport import ProjectAssertionDispatchResult
from memorii.core.semantic_ingestion.luna_recovery_dispatch import is_luna_recovery_dispatch_transition
from memorii.core.semantic_ingestion.stanza_candidate_extraction import StanzaCandidateExtractor
from memorii.core.semantic_ingestion.stanza_only_runtime import StanzaOnlyRequestV1, StanzaOnlyRuntime

TEXT = "Mira curates Orion"


class Journal:
    def __init__(self):
        self.value = None

    def read(self):
        return True, self.value

    def advance(self, *, expected, updated):
        if self.value != expected or not is_luna_recovery_dispatch_transition(expected, updated):
            return False
        self.value = updated
        return True


def _extractor(calls):
    def analyze(text, language):
        calls.append((text, language))
        return (SyntaxSentence((SyntaxToken(1, 0, "root", "mira", "PROPN", frozenset(), 0, 4),),
                               (NamedSpan(0, 4, "PERSON"),)),)
    return StanzaCandidateExtractor(analyze, fingerprints={"en": "b" * 64})


def _request():
    return StanzaOnlyRequestV1.for_source(source_id="source:one", source_digest=sha256(TEXT.encode()).hexdigest(),
        source_text=TEXT, language="en", selection_digest="a" * 64)


def _proposal():
    return ProviderSemanticProposal(mentions=(
        ProviderMention(local_id="s", mention_quote="Mira", mention_context_quote=TEXT),
        ProviderMention(local_id="o", mention_quote="Orion", mention_context_quote=TEXT)),
        facts=(ProviderFact(local_id="f", predicate_id="responsible for", subject_entity_ref="s",
            object=ProviderEntityObject(entity_ref="o"), assertion_quote=TEXT, predicate_anchor_quote="curates",
            polarity="positive", commitment="asserted"),), abstained=False)


def _runtime(calls, dispatch):
    return StanzaOnlyRuntime(extractor=_extractor(calls), manifests={"en": ("c" * 64, "b" * 64)}, selection_digest="a" * 64,
                             is_authorized=lambda _request: True, dispatch=dispatch)


def test_successful_luna_candidate_is_retained_without_stanza_or_retry():
    calls, analyzer_calls, journal = [], [], Journal()
    def dispatch(_request, *, source_text, permit):
        assert source_text == TEXT and permit()
        calls.append(1)
        return ProjectAssertionDispatchResult("accepted", dispatched=True, proposal=_proposal(), response_bytes=b"ok")
    runtime = _runtime(analyzer_calls, dispatch)
    first = runtime.extract(request=_request(), source_text=TEXT, journal=journal)
    assert first is not None and first.origin == "luna" and first.candidate is not None
    assert first.candidate.proposal.facts[0].predicate_id == "responsible for"
    assert first.candidate.semantic_status == "unverified"
    assert (first.attempts_lower_bound, first.attempts_upper_bound) == (1, 1)
    assert runtime.extract(request=_request(), source_text=TEXT, journal=journal, allow_dispatch=False) == first
    assert calls == [1] and not analyzer_calls


def test_three_confirmed_provider_failures_then_stanza_with_replay():
    calls, analyzer_calls, journal = [], [], Journal()
    def dispatch(_request, *, source_text, permit):
        assert permit()
        calls.append(1)
        return ProjectAssertionDispatchResult("retryable_failure", dispatched=True)
    runtime = _runtime(analyzer_calls, dispatch)
    first = runtime.extract(request=_request(), source_text=TEXT, journal=journal)
    assert first is not None and first.origin == "stanza" and first.candidate is not None
    assert first.candidate.stanza_analysis is not None
    assert first.candidate.stanza_analysis.analyzer_manifest_digest == "c" * 64
    assert (first.attempts_lower_bound, first.attempts_upper_bound) == (3, 3)
    assert runtime.extract(request=_request(), source_text=TEXT, journal=journal, allow_dispatch=False) == first
    assert calls == [1, 1, 1] and len(analyzer_calls) == 2


def test_stanza_fallback_retains_source_bound_unverified_fact(monkeypatch):
    sentence = SyntaxSentence(tokens=(
        SyntaxToken(1, 2, "nsubj", "mira", "PROPN", frozenset(), 0, 4),
        SyntaxToken(2, 0, "root", "curate", "VERB", frozenset(), 5, 12),
        SyntaxToken(3, 2, "obj", "orion", "PROPN", frozenset(), 13, 18)), names=())
    extractor = StanzaCandidateExtractor(lambda *_: (sentence,), fingerprints={"en": "b" * 64})
    original_extract = extractor.extract
    proposal = ProviderSemanticProposal(mentions=(
        ProviderMention(local_id="mention:0:4", mention_quote="Mira", mention_context_quote=TEXT,
                        proposed_type="open-type"),
        ProviderMention(local_id="mention:13:18", mention_quote="Orion", mention_context_quote=TEXT)),
        facts=(ProviderFact(local_id="f", predicate_id="curates", subject_entity_ref="mention:0:4",
            object=ProviderEntityObject(entity_ref="mention:13:18"), assertion_quote=TEXT,
            predicate_anchor_quote="curates", polarity="positive", commitment="asserted"),), abstained=False)
    monkeypatch.setattr(extractor, "extract", lambda **kwargs: replace(original_extract(**kwargs), proposal=proposal))
    calls = []
    def dispatch(_request, *, source_text, permit):
        assert permit()
        calls.append(1)
        return ProjectAssertionDispatchResult("retryable_failure", dispatched=True)
    runtime = StanzaOnlyRuntime(extractor=extractor, manifests={"en": ("c" * 64, "b" * 64)},
        selection_digest="a" * 64, is_authorized=lambda _request: True, dispatch=dispatch)
    result = runtime.extract(request=_request(), source_text=TEXT, journal=Journal())
    assert result is not None and result.candidate is not None
    assert result.candidate.proposal.facts == proposal.facts
    assert result.candidate.semantic_status == "unverified" and not result.candidate.rejected_members
    assert calls == [1, 1, 1]


def test_ungrounded_primary_member_is_rejected_without_retry_or_fallback():
    calls, analyzer_calls, journal = [], [], Journal()
    proposal = _proposal()
    invalid = proposal.facts[0].model_copy(update={"predicate_anchor_quote": "invented"})
    proposal = proposal.model_copy(update={"facts": (invalid,)})
    def dispatch(_request, *, source_text, permit):
        assert permit()
        calls.append(1)
        return ProjectAssertionDispatchResult("accepted", dispatched=True, proposal=proposal, response_bytes=b"ok")
    result = _runtime(analyzer_calls, dispatch).extract(request=_request(), source_text=TEXT, journal=journal)
    assert result is not None and result.origin == "luna" and result.candidate is not None
    assert not result.candidate.proposal.facts and result.candidate.rejected_members == ("f",)
    assert (result.attempts_lower_bound, result.attempts_upper_bound) == (1, 1)
    assert calls == [1] and not analyzer_calls


def test_unknown_completion_never_retries_or_invokes_stanza():
    calls, analyzer_calls, journal = [], [], Journal()
    def dispatch(_request, *, source_text, permit):
        assert permit()
        calls.append(1)
        return ProjectAssertionDispatchResult("indeterminate", dispatched=True)
    runtime = _runtime(analyzer_calls, dispatch)
    first = runtime.extract(request=_request(), source_text=TEXT, journal=journal)
    assert first is not None and first.origin == "source_only" and first.candidate is None
    assert (first.attempts_lower_bound, first.attempts_upper_bound) == (0, 1)
    assert runtime.extract(request=_request(), source_text=TEXT, journal=journal, allow_dispatch=False) == first
    assert calls == [1] and not analyzer_calls


def test_dispatched_unavailable_closes_journal_without_retry_or_stanza():
    calls, analyzer_calls, journal = [], [], Journal()
    def dispatch(_request, *, source_text, permit):
        assert permit()
        calls.append(1)
        return ProjectAssertionDispatchResult("unavailable", dispatched=True)
    runtime = _runtime(analyzer_calls, dispatch)
    first = runtime.extract(request=_request(), source_text=TEXT, journal=journal)
    assert first is not None and first.origin == "source_only"
    assert journal.value["dispatches"] == ["qualification_unavailable"]
    assert runtime.extract(request=_request(), source_text=TEXT, journal=journal, allow_dispatch=False) == first
    assert calls == [1] and not analyzer_calls


def test_stanza_fallback_preserves_repeated_native_name_offsets():
    text = "Mira met Mira."
    sentence = SyntaxSentence(tokens=(
        SyntaxToken(1, 2, "nsubj", "mira", "PROPN", frozenset(), 0, 4),
        SyntaxToken(2, 0, "root", "meet", "VERB", frozenset(), 5, 8),
        SyntaxToken(3, 2, "obj", "mira", "PROPN", frozenset(), 9, 13)),
        names=(NamedSpan(0, 4, "PER"), NamedSpan(9, 13, "PER")))
    extractor = StanzaCandidateExtractor(lambda *_: (sentence,), fingerprints={"en": "b" * 64})
    runtime = StanzaOnlyRuntime(extractor=extractor, manifests={"en": ("c" * 64, "b" * 64)},
        selection_digest="a" * 64, is_authorized=lambda _request: True,
        dispatch=lambda _request, *, source_text, permit: (
            ProjectAssertionDispatchResult("retryable_failure", dispatched=True) if permit() else
            ProjectAssertionDispatchResult("denied", dispatched=False)))
    request = StanzaOnlyRequestV1.for_source(source_id="source:repeated", source_digest=sha256(text.encode()).hexdigest(),
        source_text=text, language="en", selection_digest="a" * 64)
    result = runtime.extract(request=request, source_text=text, journal=Journal())
    assert result is not None and result.candidate is not None
    assert [(q.start, q.end) for q in result.candidate.quotes if q.field == "mention"] == [(0, 4), (9, 13)]
    assert not result.candidate.rejected_members


def test_changed_source_never_dispatches():
    calls = []
    runtime = _runtime(calls, lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("dispatched")))
    assert runtime.extract(request=_request(), source_text=TEXT + "!", journal=Journal()) is None
    assert not calls


def test_uncertain_language_does_not_prevent_luna_dispatch():
    calls, analyzer_calls = [], []
    request = StanzaOnlyRequestV1.for_source(source_id="source:one", source_digest=sha256(TEXT.encode()).hexdigest(),
        source_text=TEXT, language="und", selection_digest="a" * 64)
    def dispatch(_request, *, source_text, permit):
        assert permit()
        calls.append(1)
        return ProjectAssertionDispatchResult("accepted", dispatched=True, proposal=_proposal(), response_bytes=b"ok")
    result = _runtime(analyzer_calls, dispatch).extract(request=request, source_text=TEXT, journal=Journal())
    assert result is not None and result.origin == "luna" and result.candidate is not None
    assert result.candidate.language == "und"
    assert calls == [1] and not analyzer_calls


def test_unsupported_language_withholds_fallback_after_three_failures():
    calls, analyzer_calls = [], []
    request = StanzaOnlyRequestV1.for_source(source_id="source:one", source_digest=sha256(TEXT.encode()).hexdigest(),
        source_text=TEXT, language="zz", selection_digest="a" * 64)
    def dispatch(_request, *, source_text, permit):
        assert permit()
        calls.append(1)
        return ProjectAssertionDispatchResult("retryable_failure", dispatched=True)
    result = _runtime(analyzer_calls, dispatch).extract(request=request, source_text=TEXT, journal=Journal())
    assert result is not None and result.origin == "source_only" and result.candidate is None
    assert (result.attempts_lower_bound, result.attempts_upper_bound) == (3, 3)
    assert len(calls) == 3 and not analyzer_calls
