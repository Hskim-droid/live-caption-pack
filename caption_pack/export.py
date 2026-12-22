"""Export source captions. Speaker prefixes are opt-in for interchange."""
from __future__ import annotations
from .segments import guard
from .subtitles import dump, ms


def to_srt(events, with_speaker=False):
    rows = [e for e in events if e.is_final]
    return dump(rows, [None]*len(rows), "srt", with_speaker=with_speaker)


def to_vtt(events, with_speaker=False):
    rows = [e for e in events if e.is_final]
    return dump(rows, [None]*len(rows), "vtt", with_speaker=with_speaker)


def _ass_time(sec):
    guard(ms(sec) % 10 == 0, "ASS needs centisecond boundaries")
    h, t = divmod(ms(sec), 3600000)
    m, t = divmod(t, 60000)
    s, t = divmod(t, 1000)
    return f"{h}:{m:02d}:{s:02d}.{t//10:02d}"


def to_ass(events):
    """Conservative ASS subset. Never reinterpret text as a styling command."""
    rows = [e for e in events if e.is_final]
    dump(rows, [None]*len(rows), "vtt")
    head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\n\n"
            "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
            "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, "
            "Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            "Style: Default,Arial,56,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,3,0,2,40,40,60,1\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    parts = [head]
    for ev in rows:
        guard("," not in ev.speaker and not any(c in ev.text+ev.speaker for c in "\\{}"), "unsupported ASS markup")
        line = ev.text.replace("\n", r"\N")
        parts.append(f"Dialogue: 0,{_ass_time(ev.t0)},{_ass_time(ev.t1)},Default,{ev.speaker},0,0,0,,{line}\n")
    return "".join(parts)
