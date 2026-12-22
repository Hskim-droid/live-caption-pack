"""STT 어댑터 계약. 스트리밍과 파일 처리를 나누며 승인한 경로만 사용한다.

라우팅 규칙:
- privacy=local 이면 로컬 엔진만 쓴다. 클라우드 폴백 금지.
- privacy=cloud 이면 등록된 클라우드 엔진만 선택한다. 오타나 누락은 거부한다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Protocol

from .segments import SegmentEvent, check_session, check_lang, check_text, guard


@dataclass(frozen=True)
class SessionConfig:
    session: str
    lang: str = "ko"
    privacy: str = "local"  # local | cloud
    glossary: tuple[str, ...] = field(default_factory=tuple)
    speaker: str = "S1"

    def __post_init__(self):
        check_session(self.session)
        check_lang(self.lang)
        check_text(self.speaker, 96, allow_empty=True)
        guard(self.privacy in ("local", "cloud"), "invalid privacy mode")
        guard(isinstance(self.glossary, (tuple, list)) and len(self.glossary) <= 128, "invalid glossary")
        object.__setattr__(self, "glossary", tuple(check_text(w, 96) for w in self.glossary))


class BatchBackend(Protocol):
    name: str
    privacy: str

    def transcribe(self, path, cfg: SessionConfig) -> list[SegmentEvent]: ...


class ASRBackend(Protocol):
    name: str

    def start_session(self, cfg: SessionConfig) -> None: ...
    def push_audio(self, pcm: bytes) -> None: ...
    def close(self) -> None: ...


Emit = Callable[[SegmentEvent], None]


@dataclass
class FakeBackend:
    """계약 검증용 가짜 백엔드. 스크립트 문장을 partial로 흘려보낸다."""

    name: str = "fake"
    script: list[str] = field(default_factory=list)
    emit: Emit | None = None
    _cfg: SessionConfig | None = None
    _rev: int = 0
    _seg: int = 0
    _t: float = 0.0

    def start_session(self, cfg: SessionConfig) -> None:
        self._cfg = cfg
        self._seg = self._rev = 0
        self._t = 0.0

    def push_audio(self, pcm: bytes) -> None:
        if self.emit is None or self._cfg is None:
            return
        for text in self.script:
            self._seg += 1
            self._rev = 1
            dur = max(0.5, len(text) / 10.0)
            self.emit(
                SegmentEvent(
                    session=self._cfg.session,
                    seg=self._seg,
                    rev=self._rev,
                    state="partial",
                    t0=self._t,
                    t1=self._t + dur,
                    text=text,
                    speaker=self._cfg.speaker,
                    lang=self._cfg.lang,
                )
            )
            self._rev += 1
            self.emit(
                SegmentEvent(
                    session=self._cfg.session,
                    seg=self._seg,
                    rev=self._rev,
                    state="final",
                    t0=self._t,
                    t1=self._t + dur,
                    text=text,
                    speaker=self._cfg.speaker,
                    lang=self._cfg.lang,
                )
            )
            self._t += dur

    def close(self) -> None:
        self._cfg = None


class AdapterRouter:
    def __init__(self) -> None:
        self._local: dict[str, ASRBackend] = {}
        self._cloud: dict[str, ASRBackend] = {}

    def register_local(self, lang: str, backend: ASRBackend) -> None:
        guard(getattr(backend, "privacy", "local") == "local", "not a local engine")
        self._local[lang] = backend

    def register_cloud(self, lang: str, backend: ASRBackend) -> None:
        guard(getattr(backend, "privacy", "cloud") == "cloud", "not a cloud engine")
        self._cloud[lang] = backend

    def pick(self, cfg: SessionConfig) -> ASRBackend:
        guard(isinstance(cfg, SessionConfig) and cfg.privacy in ("local", "cloud"), "invalid configuration")
        if cfg.privacy == "local":
            backend = self._local.get(cfg.lang) or self._local.get("*")
            if backend is None:
                raise LookupError(f"no local backend for lang={cfg.lang}")
            return backend
        backend = self._cloud.get(cfg.lang) or self._cloud.get("*")
        if backend is None:
            raise LookupError(f"no cloud backend for lang={cfg.lang}")
        return backend
