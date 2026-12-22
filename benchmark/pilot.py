"""Record P0 measurements without touching audio files or external services."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from caption_pack.metrics import cer, flip_rate, latency_summary
from caption_pack.segments import SegmentEvent, guard


@dataclass(frozen=True)
class Observation:
    sample_id: str
    scene: str
    partials: list[str]
    final: SegmentEvent
    first_text_latency_us: int
    reference: str | None = None


def assess(observations: Iterable[Observation]) -> dict:
    rows = list(observations)
    guard(rows and all(row.scene in ("meeting", "lecture", "event") for row in rows), "P0 scenes required")
    output = []
    for row in rows:
        guard(row.final.is_final and type(row.first_text_latency_us) is int and row.first_text_latency_us >= 0,
              "invalid observation")
        output.append({"sample_id": row.sample_id, "scene": row.scene,
                       "cer": cer(row.reference, row.final.text), "flip_rate": flip_rate(row.partials),
                       "first_text_latency_us": row.first_text_latency_us})
    return {"rows": output, "first_text_latency": latency_summary([row["first_text_latency_us"] for row in output]),
            "reference_count": sum(row["cer"] is not None for row in output),
            "disclosure": "Synthetic test data or owner-authorized references only. No CER is reported without a reference."}
