"""The "does not sound like English" check on finished transcripts."""

from __future__ import annotations

import pytest

from parakeet_stt import language_check
from parakeet_stt.transcript import Document, Segment, Word
from tests import factories


def _window(start_ms: int, end_ms: int, words: list[tuple[int, float | None]]) -> Segment:
    """A speech window with one 300 ms word at each (start, confidence)."""
    return Segment(start_ms=start_ms, end_ms=end_ms,
                   words=[Word(text="word", start_ms=s, end_ms=s + 300, conf=c) for s, c in words])  # fmt: skip


def _doc(*segments: Segment) -> Document:
    end = max((s.end_ms for s in segments), default=0) + 1000
    return Document(app_version="0.1.0", media=factories.media(duration_ms=end, decoded_ms=end),
                    run_config=factories.run_config(), segments=list(segments))  # fmt: skip


def _english(start_ms: int, seconds: int, conf: float | None = 0.98) -> Segment:
    """Steady speech: a sure word every 400 ms."""
    end = start_ms + seconds * 1000
    return _window(start_ms, end, [(t, conf) for t in range(start_ms, end - 300, 400)])


def test_english_speech_gets_no_warning() -> None:
    doc = _doc(_english(0, 60), _english(61_000, 60))
    assert language_check.share(doc) == 0.0
    assert language_check.check(doc) is None


def test_speech_with_no_words_is_mostly_not_english() -> None:
    doc = _doc(_window(0, 60_000, []), _window(61_000, 120_000, [(70_000, 0.4)]))
    found = language_check.check(doc)
    assert found is not None and found.kind == "mostly" and found.percent == 100


def test_unsure_words_count_as_not_made_out() -> None:
    doc = _doc(_english(0, 60, conf=0.5))
    found = language_check.check(doc)
    assert found is not None and found.kind == "mostly"


def test_turns_in_another_language_are_partly() -> None:
    # 12 s of English, then 10 s the model wrote nothing for, in turns (an interpreter)
    windows = []
    for i in range(6):
        t = i * 23_000
        windows += [_english(t, 12), _window(t + 12_500, t + 22_500, [])]
    found = language_check.check(_doc(*windows))
    assert found is not None and found.kind == "partly"
    assert 40 <= found.percent <= 50


def test_short_pauses_between_words_do_not_count() -> None:
    # a sure word every 2.5 s: gaps of 2.2 s stay below the 3 s that counts
    doc = _doc(_window(0, 60_000, [(t, 0.99) for t in range(0, 60_000, 2500)]))
    assert language_check.share(doc) == 0.0


def test_too_little_speech_or_no_confidence_is_not_judged() -> None:
    assert language_check.check(_doc(_window(0, 20_000, []))) is None  # noise: under 30 s of speech
    assert language_check.check(_doc()) is None
    assert language_check.share(_doc(_english(0, 60, conf=None))) is None  # an engine without confidence


def test_the_command_line_prints_the_warning(capsys: pytest.CaptureFixture[str]) -> None:
    from parakeet_stt import cli

    cli._say_if_not_english(_doc(_window(0, 60_000, [])))
    cli._say_if_not_english(_doc(_english(0, 60)))
    err = capsys.readouterr().err.splitlines()
    assert len(err) == 1 and "does not seem to be in English (100%" in err[0]


def test_a_short_window_with_no_sure_word_counts_in_full() -> None:
    # quick replies in another language: windows under 3 s that the model wrote nothing sure in
    windows = [_english(0, 40)] + [
        _window(41_000 + i * 3000, 43_000 + i * 3000, [(41_500 + i * 3000, 0.3)]) for i in range(10)
    ]
    found = language_check.check(_doc(*windows))
    assert found is not None and found.kind == "partly" and found.percent == 33
