"""Does a recording sound like English to the speech model? A check on the finished transcript, no extra model.

The English model, given another language, writes few words there, and the ones it writes are unsure. So the share
of speech (inside the speech windows) that has no sure word within GAP_MS is a good measure of "not English":
measured on the eval lectures and the app's own English jobs it stays at or below 1 %, on Czech speech it is 98 %,
on an English talk with Czech turns in between about half. Below MIN_SPEECH_MS there is too little to judge.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

from parakeet_stt.transcript import Document

GAP_MS = 3000  # a stretch of speech this long with no sure word in it counts as not made out
SURE = 0.9  # a word at least this sure counts as made out
MIN_SPEECH_MS = 30_000
PARTLY = 0.15  # from this share on, the user is told part of the speech was not English
MOSTLY = 0.6  # from this share on, the recording as a whole does not seem to be English

Kind = Literal["mostly", "partly"]


class NotEnglish(BaseModel):
    """What to tell the user about a finished job whose speech did not all sound like English."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Kind
    percent: int  # share of the speech, 0..100


def share(doc: Document) -> float | None:
    """The share of the speech with no sure word within GAP_MS; None when it cannot be judged (too little speech, or
    an engine that gives no confidence)."""
    words = [w for s in doc.segments for w in s.words]
    if words and all(w.conf is None for w in words):
        return None
    speech = missed = 0
    for seg in doc.segments:
        speech += seg.end_ms - seg.start_ms
        edges = [seg.start_ms]
        for w in seg.words:
            if w.conf is None or w.conf >= SURE:
                edges += [w.start_ms, w.end_ms]
        edges.append(seg.end_ms)
        if len(edges) == 2:  # not one sure word: the whole window, however short (a quick reply in another language)
            missed += seg.end_ms - seg.start_ms
            continue
        for start, end in zip(edges[0::2], edges[1::2], strict=True):
            if end - start >= GAP_MS:
                missed += end - start
    if speech < MIN_SPEECH_MS:
        return None
    return missed / speech


def check(doc: Document) -> NotEnglish | None:
    """None when the speech sounds like English (or cannot be judged)."""
    s = share(doc)
    if s is None or s < PARTLY:
        return None
    return NotEnglish(kind="mostly" if s >= MOSTLY else "partly", percent=round(s * 100))
