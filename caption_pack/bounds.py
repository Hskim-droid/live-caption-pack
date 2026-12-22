"""Conservative, text-only boundary comparison for subtitle review.

Returns only warning codes. It never edits text, approves a translation, or sends data.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

NUMBERS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "영": 0, "한": 1, "하나": 1, "두": 2, "둘": 2, "세": 3, "셋": 3,
    "네": 4, "넷": 4, "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8,
    "아홉": 9, "열": 10,
}
UNITS = {
    "line": "line", "lines": "line", "줄": "line",
    "s": "s", "sec": "s", "secs": "s", "second": "s", "seconds": "s", "초": "s",
    "ms": "ms", "millisecond": "ms", "milliseconds": "ms", "밀리초": "ms",
    "min": "min", "mins": "min", "minute": "min", "minutes": "min", "분": "min",
    "h": "h", "hr": "h", "hrs": "h", "hour": "h", "hours": "h", "시간": "h",
    "%": "%", "percent": "%", "퍼센트": "%",
    "kg": "kg", "kilogram": "kg", "kilograms": "kg", "킬로그램": "kg",
    "g": "g", "gram": "g", "grams": "g", "그램": "g",
}
# ASCII word boundaries deliberately prevent Unicode case-folding lookalikes from
# becoming units. Korean suffixes such as "이하로" remain permitted after units.
UNIT = r"(?:lines?\b|seconds?\b|secs?\b|s\b|milliseconds?\b|ms\b|minutes?\b|mins?\b|min\b|hours?\b|hrs?\b|hr\b|h\b|percent\b|kg\b|kilograms?\b|grams?\b|g\b|줄|밀리초|초|분|시간|퍼센트|킬로그램|그램|%)"
NUMBER = r"(?<![\w.+,-])(?:[+-]?\d+(?:\.\d+)?|" + "|".join(sorted(map(re.escape, NUMBERS), key=len, reverse=True)) + r")(?![\d.])"
EN_REL = {
    "lt": r"under|below|less than|fewer than",
    "le": r"at most|up to|no more than",
    "gt": r"over|above|more than|greater than",
    "ge": r"at least|no less than",
}
KO_REL = {"lt": r"미만|아래", "le": r"이하", "gt": r"초과", "ge": r"이상"}


def _compile():
    parts = []
    for relation, words in EN_REL.items():
        parts.append((relation, re.compile(rf"\b(?:{words})\s+(?P<number>{NUMBER})\s*(?P<unit>{UNIT})", re.I | re.ASCII)))
    for relation, words in KO_REL.items():
        parts.append((relation, re.compile(rf"(?P<number>{NUMBER})\s*(?P<unit>{UNIT})\s*(?:{words})")))
    for relation, symbol in (("lt", r"<(?!=)"), ("le", r"(?:≤|<=)"), ("gt", r">(?!=)"), ("ge", r"(?:≥|>=)")):
        parts.append((relation, re.compile(rf"{symbol}\s*(?P<number>{NUMBER})\s*(?P<unit>{UNIT})", re.I | re.ASCII)))
    return parts


PATTERNS = _compile()


def _number(value: str):
    value = value.casefold()
    if value in NUMBERS:
        return Decimal(NUMBERS[value])
    if len(value.replace("+", "").replace("-", "").replace(".", "")) > 18:
        raise ValueError("quantity too long")
    try:
        return Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("quantity") from exc


def _items(text: str):
    """Extract only unambiguous boundary-number-unit triples."""
    if not isinstance(text, str) or len(text) > 4096:
        return []
    # Do not compatibility-normalize: for example Kelvin-sign lookalikes must
    # not become the ASCII `K` in a unit token.
    text = " ".join(text.replace("−", "-").split())
    # Avoid interpreting the second half of a range or a list as one quantity.
    if len(re.findall(r"[+-]?\d+(?:\.\d+)?", text)) > 1:
        return []
    found = []
    for relation, pattern in PATTERNS:
        for match in pattern.finditer(text):
            # "not less than" is logically interpretable but too context-sensitive
            # for this warning; keep it out rather than raising a false alarm.
            if re.search(r"\bnot\s+$", text[max(0, match.start() - 6):match.start()], re.I):
                continue
            try:
                unit = UNITS[match["unit"].casefold()]
                found.append((match.start(), match.end(), relation, _number(match["number"]), unit))
            except (KeyError, ValueError):
                return []
    # Prefer the longest phrase at one location ("no more than" over "more than").
    chosen = []
    for item in sorted(found, key=lambda x: (x[0], -(x[1] - x[0]))):
        if not any(item[0] < old[1] and old[0] < item[1] for old in chosen):
            chosen.append(item)
    return chosen


def warnings(source: str, target: str) -> tuple[str, ...]:
    """Return boundary only when both cues have one matching number and unit.

    Multiple detected boundaries are left for separate review.
    """
    left, right = _items(source), _items(target)
    if len(left) != 1 or len(right) != 1:
        return ()
    _, _, left_relation, left_number, left_unit = left[0]
    _, _, right_relation, right_number, right_unit = right[0]
    if (left_number, left_unit) != (right_number, right_unit):
        return ()
    return ("boundary",) if left_relation != right_relation else ()
