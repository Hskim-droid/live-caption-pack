"""Explicit local-only batch adapter for mlx-whisper.

The optional dependency is imported only after the privacy, model and input
checks succeed.  This module never downloads a model or sends an audio path.
"""
from __future__ import annotations

import math
import os
import warnings
from numbers import Real
from pathlib import Path
from typing import Callable, Mapping, Any

from .adapters import SessionConfig
from .segments import SegmentEvent, Word, check_text, guard


Transcriber = Callable[..., Mapping[str, Any]]


class IncompleteWords(UserWarning):
    """The cue is present but word-level timing is incomplete."""


def scalar(x):
    guard(isinstance(x, Real) and not isinstance(x, bool) and math.isfinite(x),
          "invalid local result number")
    return float(x)


class MlxWhisperBatch:
    """Turn a completed local file into final caption events.

    ``model_dir`` must already exist locally.  Tests can inject ``transcriber``
    so importing this module does not require MLX or an audio decoder.
    """

    name = "mlx-whisper"
    privacy = "local"

    def __init__(self, model_dir: str | Path, transcriber: Transcriber | None = None) -> None:
        model = Path(model_dir)
        guard(model.is_dir() and not model.is_symlink(), "local model is unavailable")
        self._model = model.resolve()
        self._transcriber = transcriber

    def _load(self) -> Transcriber:
        if self._transcriber is not None:
            return self._transcriber
        guard(os.environ.get("HF_HUB_OFFLINE") == "1", "start with HF_HUB_OFFLINE=1")
        def present(name):
            file = self._model / name
            return not file.is_symlink() and file.is_file() and file.stat().st_size > 0
        guard(present("config.json") and (present("weights.safetensors")
              if (self._model/"weights.safetensors").exists() else present("weights.npz")),
              "local MLX files are incomplete")
        try:
            from huggingface_hub import constants
            guard(constants.HF_HUB_OFFLINE, "restart with offline mode set before import")
            import mlx_whisper
        except ImportError as exc:
            raise RuntimeError("local mlx-whisper dependency is unavailable") from exc
        return mlx_whisper.transcribe

    @staticmethod
    def _word(raw: Mapping[str, Any], start: float, end: float) -> Word | None:
        if not isinstance(raw, Mapping) or not isinstance(raw.get("word"), str):
            return None
        text = raw["word"].strip()
        if not text:
            return None
        try:
            t0, t1 = scalar(raw["start"]), scalar(raw["end"])
            probability = raw.get("probability")
            p = None if probability is None else scalar(probability)
            if not (start <= t0 <= t1 <= end):
                return None
            return Word(text, t0, t1, p)
        except (KeyError, TypeError, ValueError):
            return None

    def transcribe(self, path: str | Path, cfg: SessionConfig) -> list[SegmentEvent]:
        """Return final events only.  Rejected inputs never trigger an import."""
        guard(isinstance(cfg, SessionConfig) and cfg.privacy == "local", "local session required")
        audio = Path(path)
        guard(audio.is_file() and not audio.is_symlink(), "local input is unavailable")
        # The file object is not opened here.  The decoder receives the local path only.
        guard(self._model.is_dir() and self._model.resolve()==self._model,"local model is unavailable")
        transcriber = self._load()
        guard(self._model.is_dir() and self._model.resolve()==self._model,"local model is unavailable")
        raw = transcriber(str(audio.resolve()), path_or_hf_repo=str(self._model), word_timestamps=True,
                            condition_on_previous_text=False, language=cfg.lang,
                            initial_prompt=", ".join(cfg.glossary) if cfg.glossary else None)
        guard(isinstance(raw, Mapping) and isinstance(raw.get("segments"), list), "invalid local result")
        language = raw.get("language", cfg.lang)
        out: list[SegmentEvent] = []
        for source in raw["segments"]:
            guard(isinstance(source, Mapping) and isinstance(source.get("text"), str), "invalid segment")
            silence = scalar(source.get("no_speech_prob", 0.0))
            guard(0 <= silence <= 1, "invalid probability")
            text = source["text"].strip()
            if silence > 0.8 or not text:
                continue
            check_text(text, multiline=True)
            start, end = scalar(source.get("start")), scalar(source.get("end"))
            metadata = source.get("words", [])
            guard(isinstance(metadata,(list,tuple)), "invalid words")
            words = tuple(filter(None, (self._word(w, start, end) for w in metadata)))
            if len(words) != len(metadata):
                warnings.warn("some word times were invalid", IncompleteWords, stacklevel=2)
            guard(language==cfg.lang, "unexpected transcription language")
            out.append(SegmentEvent(session=cfg.session, seg=len(out) + 1, rev=1, state="final",
                                    t0=start, t1=end, text=text, speaker=cfg.speaker,
                                    lang=language, words=words))
        return out
