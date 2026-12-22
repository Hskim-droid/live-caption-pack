"""Readability checks are separate from timing. Never add time that the cue does not have."""
from __future__ import annotations

from dataclasses import dataclass
from itertools import accumulate
from math import isfinite
import unicodedata

from .segments import SegmentEvent, guard


@dataclass(frozen=True)
class LayoutConfig:
    chars_per_line: int = 16
    max_lines: int = 2
    cps: float = 15.0

    def __post_init__(self):
        guard(type(self.chars_per_line) is int and 1 <= self.chars_per_line <= 200, "invalid line width")
        guard(type(self.max_lines) is int and 1 <= self.max_lines <= 8, "invalid line count")
        guard(type(self.cps) in (int, float) and 0 < self.cps <= 100 and isfinite(self.cps), "invalid reading speed")


@dataclass(frozen=True)
class Cue:
    start_ms: int
    end_ms: int
    lines: tuple[str, ...]
    cps: float
    flags: tuple[str, ...]


def _lines(text, width):
    """Soft wrap at words. Keep long identifiers whole and flag them for editorial review."""
    lines = []
    for original in text.splitlines():
        line = ""
        for word in original.split():
            if line and len(line) + 1 + len(word) > width:
                lines.append(line)
                line = ""
            line = (line + " " + word if line else word)
        if line:
            lines.append(line)
    return lines


def wrap_segment(ev: SegmentEvent, cfg=LayoutConfig()):
    """A single screen only. Use layout_cues to preserve every line of longer material."""
    lines = _lines(ev.text, cfg.chars_per_line)
    guard(len(lines) <= cfg.max_lines and all(len(s) <= cfg.chars_per_line for s in lines),
          "needs pagination or manual line break, use layout_cues")
    return lines


def layout_cues(ev: SegmentEvent, cfg=LayoutConfig()):
    lines = _lines(ev.text, cfg.chars_per_line)
    if not lines:
        return []
    pages = [lines[i:i+cfg.max_lines] for i in range(0, len(lines), cfg.max_lines)]
    counts = [sum(len(unicodedata.normalize("NFC", "".join(line.split()))) for line in page) for page in pages]
    total = sum(counts)
    start, end = round(ev.t0 * 1000), round(ev.t1 * 1000)
    guard(end-start >= len(pages), "not enough time for all pages")
    cuts = [start]
    for n, weight in enumerate(accumulate(counts[:-1]), 1):
        position = start + (weight*(end-start)+total//2)//total
        cuts.append(min(end-len(pages)+n, max(cuts[-1]+1, position)))
    cuts.append(end)
    out = []
    for i, (page, chars) in enumerate(zip(pages, counts, strict=True)):
        cps = chars * 1000 / (cuts[i+1]-cuts[i])
        flags = []
        if cps > cfg.cps:
            flags.append("reading_speed")
        if any(len(line) > cfg.chars_per_line for line in page):
            flags.append("unbreakable_token")
        if len(pages) > 1:
            flags.append("estimated_split")
        out.append(Cue(cuts[i], cuts[i+1], tuple(page), cps, tuple(flags)))
    return out


def warnings(ev, cfg=LayoutConfig()):
    try:
        parts = layout_cues(ev, cfg)
    except ValueError:
        return ("impossible_split",)
    return tuple(sorted({tag for c in parts for tag in c.flags}))
