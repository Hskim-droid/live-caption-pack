"""Local Korean/English translation. Only read the three data files needed from a known package."""
from __future__ import annotations
from dataclasses import dataclass
import hashlib
import importlib.metadata
import io
import json
from pathlib import Path
import platform
import zipfile
from .segments import check_text, guard

# Identity of the two packages tested here. No automatic download or global model installation.
PACKAGES = {
    ("ko", "en"): (118852077, "6da8f3db6ca40f42b1875570a1c06856f6e17c7ef62845d85de217ba548c1471"),
    ("en", "ko"): (120789009, "e03d8e65e6d44525ec5808c3409fcf8728c76c2c76925372b6d3dc3278de17fc"),
}


def read_package(path, src, dst):
    guard((src, dst) in PACKAGES, "unsupported language pair")
    path = Path(path)
    size, expected = PACKAGES[(src, dst)]
    guard(not path.is_symlink() and path.is_file() and path.stat().st_size == size, "check model package")
    with path.open("rb") as f:
        raw = f.read(size + 1)
    guard(len(raw) == size and hashlib.sha256(raw).hexdigest() == expected, "model digest mismatch")
    root = f"{src}_{dst}/"
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        meta = json.loads(z.read(root + "metadata.json"))
        guard(meta["from_code"] == src and meta["to_code"] == dst and meta["package_version"] == "1.1", "language mismatch")
        spm = z.read(root + "sentencepiece.model")
        model = {k: z.read(root+"model/"+k) for k in ("model.bin", "shared_vocabulary.txt")}
    return spm, model


@dataclass(frozen=True)
class Candidate:
    text: str
    flags: tuple[str, ...] = ()


class LocalMT:
    privacy = "local"
    name = "argos-ct2"
    max_pieces = 240

    def __init__(self, path, src, dst, beam=4, threads=2):
        guard(type(beam) is int and 1 <= beam <= 6, "beam 1..6")
        guard(type(threads) is int and 1 <= threads <= 8, "threads 1..8")
        spm, model = read_package(path, src, dst)
        import ctranslate2
        import sentencepiece

        self.src, self.dst, self.beam = src, dst, beam
        self._tok = sentencepiece.SentencePieceProcessor(model_proto=spm)
        self._engine = ctranslate2.Translator(f"{src}_{dst}", files=model, device="cpu", compute_type="float32",
                                             inter_threads=1, intra_threads=threads)
        self.profile = dict(pair=[src, dst], engine=self.name, digest=PACKAGES[(src, dst)][1],
                            beam=beam, precision="float32", threads=threads, arch=platform.machine(),
                            versions={k: importlib.metadata.version(k) for k in ("ctranslate2", "sentencepiece")})

    def render(self, text):
        check_text(text, multiline=True)
        pieces = self._tok.encode(" ".join(text.split()), out_type=str)
        guard(bool(pieces), "empty tokenization")
        if len(pieces) > self.max_pieces:
            return Candidate("", ("long_input",))
        result = self._engine.translate_batch([pieces], beam_size=self.beam, max_input_length=0,
                                              max_decoding_length=384, return_scores=False)[0]
        tokens = result.hypotheses[0]
        if len(tokens) >= 384:
            return Candidate("", ("length_limit",))
        # Retain copied proper nouns even if they are unknown in the source vocabulary.
        out = "".join(tokens).replace("\u2581", " ").strip()
        if not out:
            return Candidate("", ("empty_translation",))
        try:
            check_text(out)
        except ValueError:
            return Candidate("", ("invalid_translation",))
        return Candidate(out, ("unknown_token",) if "<unk>" in out else ())
