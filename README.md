# live-caption-pack (`openbox-translate`)

오프라인 우선 자막 호환 및 로컬 한·영 자막 번역·대조 툴킷 (`v0.2.1`, Python `>=3.11`, 코어 외부 의존성 없음).

Offline-first subtitle compatibility and local Korean/English translation & verification toolkit (`v0.2.1`, Python `>=3.11`, zero required core dependencies).

## Scope / 범위
- **Included**: `caption_pack/` core CLI (`openbox-translate`), subtitle format & negative-expression compatibility checks, WebSocket `gateway.py`, `clients/`, `examples/`, `benchmark/`, and offline unit tests (`tests/`).
- **Optional extras** (see `pyproject.toml`): `editor` (`fastapi`, `uvicorn`, `websockets`), `mcp` (`mcp>=1.23.1,<2`), `argos` (`ctranslate2`, `sentencepiece`), `mlx` (`mlx-whisper` on Apple Silicon macOS), `test` (`httpx`).
- **Status**: Local prototype verified by offline unit tests only. Real-world editor playback, end-user timing, and time-saving effects are unmeasured (`0` external field observations).

## Quick Verification / 오프라인 검증

```bash
python3 -B -m unittest discover -s tests -p "test_*.py"
```

## License
MIT License. See [LICENSE](LICENSE).
