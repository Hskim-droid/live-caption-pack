"""Local, explicit metrics for a disclosed reference transcript."""
from __future__ import annotations

from math import ceil, isfinite
import re
import unicodedata

from .segments import guard

_PUNCT = re.compile(r"[\s\.,!?\"'“”‘’·…\-:;()\[\]]+")


def normalize(text: str) -> str:
    guard(isinstance(text, str), "text required")
    return _PUNCT.sub("", unicodedata.normalize("NFC", text)).lower()


def edit_distance(left: str, right: str) -> int:
    previous = list(range(len(right) + 1))
    for i, char in enumerate(left, 1):
        current = [i]
        for j, other in enumerate(right, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1,
                               previous[j - 1] + (char != other)))
        previous = current
    return previous[-1]


def cer(reference: str | None, hypothesis: str) -> float | None:
    """Character error rate, or None when no reference was authorized."""
    guard(isinstance(hypothesis, str), "hypothesis required")
    if reference is None:
        return None
    ref = normalize(reference)
    guard(bool(ref), "nonempty reference required")
    return edit_distance(ref, normalize(hypothesis)) / len(ref)


def flip_rate(partials: list[str]) -> float | None:
    """Share of consecutive partials that retract already-visible text."""
    guard(isinstance(partials, list) and all(isinstance(item, str) for item in partials), "partials required")
    if len(partials) < 2:
        return None
    flips = 0
    for earlier, later in zip(partials, partials[1:]):
        shared = 0
        for a, b in zip(earlier, later):
            if a != b:
                break
            shared += 1
        flips += shared < len(earlier)
    return flips / (len(partials) - 1)


def percentile_us(samples: list[int], value: int) -> int | None:
    guard(value in (50, 95), "unsupported percentile")
    if not samples:
        return None
    guard(all(type(item) is int and item >= 0 for item in samples), "invalid latency")
    return sorted(samples)[ceil(len(samples) * value / 100) - 1]


def latency_summary(samples: list[int], unit: str = "us") -> dict[str, int | str | None]:
    guard(unit in ("us", "ms"), "unsupported unit")
    return {"unit": unit, "count": len(samples), "p50": percentile_us(samples, 50),
            "p95": percentile_us(samples, 95)}
