"""Only accepted partial events advance stability. Separate instances belong to separate sessions."""
from __future__ import annotations

from collections import deque
from os.path import commonprefix

from .segments import guard


class LocalAgreementStabilizer:
    def __init__(self, history=2):
        guard(type(history) is int and 2 <= history <= 32, "history must be in 2..32")
        self.history = history
        self._partials = {}
        self._committed = {}

    def push_partial(self, seg, text):
        hist = self._partials.setdefault(seg, deque(maxlen=self.history))
        hist.append(text)
        committed = self._committed.get(seg, "")
        if len(hist) == self.history:
            prefix = commonprefix(list(hist))
            # Protect word boundaries in agglutinative languages. A partial word can still grow.
            end = max((i for i, c in enumerate(prefix) if c.isspace()), default=0)
            agreed = prefix[:end].rstrip()
            if len(agreed) > len(committed) and agreed.startswith(committed):
                self._committed[seg] = committed = agreed
        # On disagreement keep the previous prefix internally, but never append incompatible text.
        if not text.startswith(committed):
            return "", text
        return committed, text[len(committed):]

    def committed(self, seg):
        return self._committed.get(seg, "")

    def reset_segment(self, seg):
        self._partials.pop(seg, None)
        self._committed.pop(seg, None)
