"""Small, loss-intolerant UTF-8 SRT / WebVTT subset for a local editor."""
from __future__ import annotations

from html import escape
import re
import unicodedata
from .segments import SegmentEvent, check_text, check_session, check_lang, guard

MAX_BYTES = 1_048_576
MAX_CUES = 1000
ID = re.compile(r"[1-9][0-9]{0,8}")
SRT = re.compile(r"[0-9]{2}:[0-5][0-9]:[0-5][0-9],[0-9]{3}")
VTT = re.compile(r"(?:[0-9]{2}:)?[0-5][0-9]:[0-5][0-9]\.[0-9]{3}")
HEAD = re.compile(r"(?:NOTE(?:[ \t].*)?|REGION|STYLE|WEBVTT)\Z")
ESCAPES = {"&amp;": "&", "&lt;": "<", "&gt;": ">"}


def ms(value):
    return round(value * 1000)


def timecode(value, fmt):
    h, t = divmod(ms(value), 3_600_000)
    m, t = divmod(t, 60_000)
    s, t = divmod(t, 1000)
    sep = "," if fmt == "srt" else "."
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{t:03d}"


def parse_time(value, fmt):
    guard((VTT if fmt == "vtt" else SRT).fullmatch(value), "invalid or unsupported timing")
    parts = [int(s) for s in re.split(r"[:,.]", value)]
    if len(parts) == 3:
        parts.insert(0, 0)
    h, m, s, t = parts
    return (h * 3_600_000 + m * 60_000 + s * 1000 + t) / 1000


def label_ok(label):
    check_text(label, 128)
    guard(label == label.strip() and not HEAD.fullmatch(label) and "-->" not in label
          and not any(x in label for x in "<>"), "invalid or unsupported cue identifier")


def plain(value, fmt):
    check_text(value, multiline=True)
    guard("-->" not in value and "\ufeff" not in value, "timing marker in caption")
    if fmt == "srt":
        guard(not re.search(r"[<>]|\{\\|&(?:[a-zA-Z]+|#\w+);", value), "use plain text SRT")
    return value


def outer_blank_lines(text):
    """Skip only empty lines before a numbered SRT. Keep a WebVTT signature first."""
    data = text.rstrip("\n")
    if data.startswith("\n"):
        trimmed = data.lstrip("\n")
        if re.match(r"[1-9][0-9]{0,8}\n", trimmed):
            return trimmed
    return data


def parse(text, session, language):
    check_session(session)
    check_lang(language)
    guard(type(text) is str and 0 < len(text.encode("utf8")) <= MAX_BYTES, "invalid size")
    text = outer_blank_lines(text.removeprefix("\ufeff").replace("\r\n", "\n"))
    guard(text.strip() and "\r" not in text and "\ufeff" not in text, "empty or unsupported file")
    fmt = "vtt" if text.startswith("WEBVTT\n\n") else "srt"
    blocks = re.split(r"\n{2,}", text)
    if fmt == "vtt":
        blocks = blocks[1:]
    guard(0 < len(blocks) <= MAX_CUES, "cue count")
    rows, labels, used = [], [], set()
    numeric = True
    for i, block in enumerate(blocks, start=1):
        try:
            lines = block.split("\n")
            guard(len(lines) >= 2, "incomplete cue")
            name = None
            if "-->" not in lines[0]:
                name = lines.pop(0)
                label_ok(name)
                n = unicodedata.normalize("NFC", name)
                guard(n not in used, "duplicate cue identifier")
                used.add(n)
            if fmt == "srt":
                guard(name and ID.fullmatch(name), "positive SRT number required")
            if name is None or not ID.fullmatch(name):
                numeric = False
            times = re.split(r"[ \t]+-->[ \t]+", lines.pop(0))
            guard(len(times) == 2, "time pair required")
            start, end = (parse_time(x, fmt) for x in times)
            guard(not rows or rows[-1][0] <= start, "out of order")
            content = "\n".join(lines)
            if fmt == "vtt":
                guard(not re.search(r"[<>]|&(?!(?:amp|lt|gt);)(?:[a-zA-Z]+|#\w+);", content),
                      "WebVTT markup is unsupported")
                content = re.sub(r"&(?:amp|lt|gt);", lambda m: ESCAPES[m[0]], content)
            rows.append((start, end, plain(content, fmt)))
            labels.append(name)
        except ValueError as exc:
            raise ValueError(f"cue {i} / {exc}") from None
    events = [SegmentEvent(session, int(labels[i]) if numeric else i+1, 1, "final", a, b, t,
                           speaker="", lang=language) for i, (a, b, t) in enumerate(rows)]
    return events, labels


def dump(events, labels, fmt, *, with_speaker=False):
    guard(fmt in ("srt","vtt") and len(labels) == len(events) <= MAX_CUES, "invalid format or count")
    blocks = ["WEBVTT"] if fmt == "vtt" else []
    seen, keys = set(), set()
    session, last = None, -1
    for i, (ev, label) in enumerate(zip(events, labels, strict=True), start=1):
        if session is None:
            session = ev.session
        guard(ev.is_final and ev.t0 >= last and ev.session == session and ev.seg not in keys, "unstable sequence")
        keys.add(ev.seg)
        last = ev.t0
        if fmt == "srt":
            guard(label is None or ID.fullmatch(label), "use VTT to preserve non-numeric identifiers")
            label = str(i) if label is None else label
        if label is not None:
            label_ok(label)
            n = unicodedata.normalize("NFC", label)
            guard(n not in seen, "duplicate cue identifier")
            seen.add(n)
        text = plain((ev.speaker + ": " if with_speaker and ev.speaker else "") + ev.text, fmt)
        if fmt == "vtt":
            text = escape(text, quote=False)
        head = label+"\n" if label is not None else ""
        blocks.append(f"{head}{timecode(ev.t0, fmt)} --> {timecode(ev.t1, fmt)}\n{text}")
    return "\n\n".join(blocks) + ("\n\n" if blocks else "")
