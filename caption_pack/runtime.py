"""Explicit per-process runtime selection. No installation, downloads or cloud fallback."""
from __future__ import annotations
from contextlib import contextmanager
from pathlib import Path
from threading import RLock

from .hy_mt import HyEngine, digest
from .local_mt import LocalMT
from .segments import guard

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / "_대용량"
BINARY = STORE / "llama-b12977" / "llama-server"
MODEL = STORE / "언어모델" / "Hy-MT3-1.8B-Q8_0.gguf"
SERVER_SHA = "4f93ed7028b726f0df2db407d81621d939c7afff92625abd48ae1bba8f74bed6"


class Argos:
    name = "argos-ct2"
    privacy = "local"

    def __init__(self, directory):
        self._root = directory
        self._engines = {}
        self._lock = RLock()

    def select(self, src):
        with self._lock:
            if src not in self._engines:
                dst = {"ko":"en", "en":"ko"}[src]
                self._engines[src] = LocalMT(self._root / f"{src}_{dst}-1_1.argosmodel", src, dst)
            return self._engines[src]


def options(parser):
    parser.add_argument("--engine", choices=("manual", "hy", "argos"), default="manual")
    parser.add_argument("--server", type=Path, help="local llama-server binary")
    parser.add_argument("--model", type=Path, help="local GGUF file or Argos package directory")


def label(engine):
    if engine is None:
        return "manual"
    if isinstance(engine, HyEngine):
        p=engine.profile
        return f"Hy-MT{p['generation']} 1.8B · {p['quant']}"
    return engine.name


@contextmanager
def running(args):
    if args.engine == "manual":
        guard(not args.server and not args.model, "specify the engine")
        yield None
    elif args.engine == "hy":
        server=args.server or BINARY
        if not args.server:
            from .setup import check
            check(server.parent)
        with HyEngine(server, args.model or MODEL) as engine:
            yield engine
    elif args.engine == "argos":
        guard(args.server is None,"no server for Argos")
        root=args.model or MODEL.parent
        guard(root.is_dir() and not root.is_symlink(), "Argos package directory unavailable")
        for pair in ("ko_en", "en_ko"):
            guard((root / f"{pair}-1_1.argosmodel").is_file(), "both offline packages required")
        yield Argos(root)
    else:
        raise ValueError("select a supported local engine")
