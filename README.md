# live-caption-pack (`openbox-translate`)

오프라인 우선 자막 호환 및 로컬 한·영 자막 번역·대조 툴킷 (`v0.2.2`, Python `>=3.11`, 코어 외부 의존성 없음).

Offline-first subtitle compatibility and local Korean/English translation & verification toolkit (`v0.2.2`, Python `>=3.11`, zero required core dependencies).

## 10-Second Quickstart / 10초 빠른 시작

```bash
python3 -B -m unittest discover -s tests -p "test_*.py"
python3 -B -m caption_pack inspect examples/meeting.srt --src en --terms examples/terms.json
python3 -B -m caption_pack inspect examples/briefing.vtt --src ko
```

## Scope / 범위
- **Included**: `caption_pack/` core CLI (`openbox-translate`), subtitle format & negative-expression compatibility checks, edit-triggered review invalidation, WebSocket `gateway.py`, `clients/`, `examples/`, `benchmark/`, and offline unit tests (`tests/`).
- **Optional extras** (see `pyproject.toml`): `editor` (`fastapi`, `uvicorn`, `websockets`), `mcp` (`mcp>=1.23.1,<2`), `argos` (`ctranslate2`, `sentencepiece`), `mlx` (`mlx-whisper` on Apple Silicon macOS), `test` (`httpx`).

## Local Dogfooding & Container Round-Trip (`v0.2.2`, `sample="self"`)
- Offline unit tests: **`77/77 OK` (`0.565s`)**.
- Real CLI workflow (`python3 -B -m caption_pack`):
  - `inspect` verified on `examples/meeting.srt` (`4` EN cues) and `examples/briefing.vtt` (`3` KO cues).
  - Edit-triggered review invalidation verified (`checked` reset to `False` upon target edit; restored only after explicit re-check).
  - `export --mode reviewed` verified for both `.srt` and `.vtt`.
- FFmpeg / ffprobe container round-trip (`12s` synthetic clip, `4/4` cues preserved each):
  - `MKV` (`subrip`): **`4/4` cues round-trip OK**
  - `MP4` (`mov_text`): **`4/4` cues round-trip OK**
  - `WebM` (`webvtt`): **`4/4` cues round-trip OK**
- **Status disclosure**: Human NLE visual/audio review (DaVinci Resolve / Premiere Pro) and external field observations remain **`0` / unmeasured**.

## NLE Interchange Notes
- **DaVinci Resolve / Adobe Premiere Pro**: Export reviewed `.srt` or `.vtt` sidecars for direct timeline import; manual visual/audio verification is recommended before final delivery.
- **Peer OSS tools**: Complements Subtitle Edit (300+ formats, local Whisper) and Aegisub (ASS/SSA styling) by adding deterministic review invalidation and receipt hashing.

## License
MIT License. See [LICENSE](LICENSE).

<!-- mcp-name: io.github.Hskim-droid/live-caption-pack -->
