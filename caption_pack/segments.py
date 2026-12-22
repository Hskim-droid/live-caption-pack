"""One ordered, immutable event per (session, segment, revision). No implicit conversions."""
from __future__ import annotations

from dataclasses import dataclass, field
import math
import re
from types import MappingProxyType
from typing import Literal, Mapping

State = Literal["partial", "final", "edited"]
MAX_TIME = 360000
MAX_TEXT = 4096
_INVALID = re.compile(r"[\x00-\x09\x0b-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069\ud800-\udfff]")


def guard(ok, message):
    if not ok:
        raise ValueError(message)


def check_text(value, limit=MAX_TEXT, multiline=False, allow_empty=False):
    guard(isinstance(value, str) and len(value) <= limit and not _INVALID.search(value), "invalid text")
    guard(multiline or "\n" not in value, "unexpected line break")
    guard((allow_empty and not value) or (value.strip() and all(s.strip() for s in value.split("\n"))), "empty line")
    return value


def check_session(value):
    guard(isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", value), "invalid session")
    return value


def check_lang(value):
    guard(isinstance(value, str) and re.fullmatch(r"[a-z]{2,3}(?:-[a-zA-Z0-9]{2,8}){0,3}", value), "invalid language")
    return value


def _number(v):
    return type(v) in (int, float) and 0 <= v <= MAX_TIME and math.isfinite(v)


@dataclass(frozen=True, slots=True)
class Word:
    w: str
    t0: float
    t1: float
    p: float | None = None

    def __post_init__(self):
        check_text(self.w, 256)
        guard(_number(self.t0) and _number(self.t1) and self.t0 <= self.t1, "invalid word times")
        guard(self.p is None or (_number(self.p) and self.p <= 1), "invalid word probability")

    def to_dict(self):
        return {"w": self.w, "t0": self.t0, "t1": self.t1, "p": self.p}

    @classmethod
    def from_dict(cls, d):
        guard(isinstance(d, dict) and {"w", "t0", "t1"} <= d.keys() <= {"w", "t0", "t1", "p"}, "invalid word")
        return cls(**d)


@dataclass(frozen=True, slots=True)
class SegmentEvent:
    session: str
    seg: int
    rev: int
    state: State
    t0: float
    t1: float
    text: str
    speaker: str = "S1"
    lang: str = "ko"
    words: tuple[Word, ...] = field(default_factory=tuple)
    tr: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self):
        check_session(self.session)
        check_lang(self.lang)
        check_text(self.speaker, 96, allow_empty=True)
        check_text(self.text, multiline=True, allow_empty=True)
        guard(self.state in ("partial", "final", "edited"), "invalid state")
        guard(type(self.seg) is int and 0 <= self.seg < 2**31, "invalid segment")
        guard(type(self.rev) is int and 1 <= self.rev < 2**31, "invalid revision")
        guard(_number(self.t0) and _number(self.t1) and self.t1 < MAX_TIME
              and round(self.t0 * 1000) < round(self.t1 * 1000), "invalid time interval")
        guard(isinstance(self.words, (tuple, list)) and len(self.words) <= 1024, "invalid words")
        previous = self.t0
        for w in self.words:
            guard(isinstance(w, Word) and previous <= w.t0 <= w.t1 <= self.t1, "unaligned word")
            previous = w.t0
        object.__setattr__(self, "words", tuple(self.words))
        guard(isinstance(self.tr, Mapping) and len(self.tr) <= 12 and (self.is_final or not self.tr), "invalid translations")
        for lang, text in self.tr.items():
            guard(check_lang(lang) != self.lang, "same target language")
            check_text(text, multiline=True)
        object.__setattr__(self, "tr", MappingProxyType(dict(self.tr)))

    @property
    def is_final(self):
        return self.state in ("final", "edited")

    def to_dict(self):
        return dict(session=self.session, seg=self.seg, rev=self.rev, state=self.state,
                    t0=self.t0, t1=self.t1, speaker=self.speaker, lang=self.lang, text=self.text,
                    words=[w.to_dict() for w in self.words], tr=dict(self.tr))

    @classmethod
    def from_dict(cls, d, session=None):
        required = {"seg", "rev", "state", "t0", "t1", "text"}
        guard(isinstance(d, dict) and required <= d.keys() <= required | {"session", "speaker", "lang", "words", "tr"}, "invalid fields")
        sid = d.get("session", session)
        guard(session is None or sid == session, "conflicting session")
        words = d.get("words", [])
        guard(isinstance(words, list) and len(words) <= 1024, "invalid words")
        return cls(**(d | dict(session=sid, words=tuple(Word.from_dict(w) for w in words))))


class SegmentStore:
    def __init__(self):
        self._data: dict[str, dict[int, SegmentEvent]] = {}

    def apply(self, ev: SegmentEvent) -> tuple[SegmentEvent, str]:
        guard(isinstance(ev, SegmentEvent) and ev.text.strip(), "empty segment")
        box = self._data.setdefault(ev.session, {})
        prev = box.get(ev.seg)
        if prev is not None:
            if ev.rev < prev.rev:
                return prev, "stale"
            if ev.rev == prev.rev:
                guard(ev == prev, "revision conflict")
                return prev, "duplicate"
            guard(ev.lang == prev.lang and not (prev.is_final and not ev.is_final)
                  and not (prev.state == "edited" and ev.state != "edited"), "state regression")
        box[ev.seg] = ev
        return ev, "accepted"

    def put(self, ev):
        return self.apply(ev)[0]

    def get(self, session, seg):
        return self._data.get(session, {}).get(seg)

    def list(self, session):
        return sorted(self._data.get(session, {}).values(), key=lambda e: (e.t0, e.seg))

    def finals(self, session):
        return [e for e in self.list(session) if e.is_final]

    def discard(self, session):
        self._data.pop(session, None)
