# live-caption-pack (`openbox-translate`)

**Offline-first SRT/WebVTT subtitle compatibility, deterministic review invalidation, and local KO/EN translation toolkit (CLI, WebSocket gateway, stdio MCP server).**

Zero required core dependencies (Python `>=3.11` stdlib). No cloud API keys required. Every cue edit deterministically invalidates stale human review state before export.

[![CI](https://github.com/Hskim-droid/live-caption-pack/actions/workflows/ci.yml/badge.svg)](https://github.com/Hskim-droid/live-caption-pack/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

---

## Why `live-caption-pack`?

| Capability | `live-caption-pack` | Subtitle Edit | Raw Whisper CLI | Raw FFmpeg |
| :--- | :---: | :---: | :---: | :---: |
| **Core Runtime Dependencies** | **0 (Python stdlib)** | .NET desktop app | PyTorch / heavy models | C binary |
| **Deterministic Review Invalidation** | **Yes (edit resets `checked`)** | Manual | No | No |
| **W3C WebVTT & SRT Conformance Tests** | **Yes (`81/81` offline suite)** | Editor rules | Partial | Mux/demux only |
| **KO/EN Negative-Expression Checks** | **Yes (glossary + negation)** | Manual | No | No |
| **Local WebSocket Gateway & stdio MCP** | **Built-in (optional extras)** | No | No | No |
| **Container Round-Trip Verified** | **MKV / MP4 / WebM (`4/4` cues)** | N/A | N/A | Native |

---

## 10-Second Quickstart

```bash
python3 -B -m unittest discover -s tests -p "test_*.py"
python3 -B -m caption_pack inspect examples/meeting.srt --src en --terms examples/terms.json
python3 -B -m caption_pack inspect examples/briefing.vtt --src ko
```

### Optional Extras (`pyproject.toml`)
- `editor`: `fastapi`, `uvicorn`, `websockets` (browser-side review UI & `gateway.py`)
- `mcp`: `mcp>=1.23.1,<3` (stdio MCP server declared in `server.json`)
- `argos`: `ctranslate2`, `sentencepiece` (local offline KO/EN translation)
- `mlx`: `mlx-whisper==0.4.3` (Apple Silicon macOS local speech transcription)
- `test`: `httpx` (integration tests for editor/gateway endpoints)

```bash
pip install -e ".[editor,test]"
# MCP server entry (after PyPI publishing is linked):
# uvx live-caption-pack mcp
```

---

## Measured Local Verification (`v0.2.3`, `sample="self"`)

- **Offline unit & conformance suite**: **`81/81 OK`** (includes W3C WebVTT header/cue/timestamp vectors and SRT edge-case conformance).
- **Real CLI workflow (`python3 -B -m caption_pack`)**:
  - `inspect` verified on `examples/meeting.srt` (`4` EN cues) and `examples/briefing.vtt` (`3` KO cues).
  - Edit-triggered review invalidation verified (`checked` resets to `False` on target edit; restored only on explicit re-check).
  - `export --mode reviewed` verified for both `.srt` and `.vtt`.
- **FFmpeg / ffprobe container round-trip** (`12s` synthetic clip, `4/4` cues preserved):
  - `MKV` (`subrip`): **`4/4` cues OK**
  - `MP4` (`mov_text`): **`4/4` cues OK**
  - `WebM` (`webvtt`): **`4/4` cues OK**
- **Honest status disclosure**: Human NLE visual/audio review (DaVinci Resolve / Premiere Pro) and external field observations remain **`0` / unmeasured**.

---

## NLE Interchange Notes
- **DaVinci Resolve / Adobe Premiere Pro**: Export reviewed `.srt` or `.vtt` sidecars for direct timeline import; manual visual/audio verification is recommended before final delivery.
- **Peer OSS tools**: Complements Subtitle Edit (300+ formats, local Whisper) and Aegisub (ASS/SSA styling) by adding deterministic review invalidation and receipt hashing.

## 한국어 요약
`live-caption-pack`은 코어 외부 의존성 없이(Python `>=3.11`) 오프라인 환경에서 SRT/WebVTT 자막 호환성 검사, 수정 시 검수 상태 자동 무효화, 로컬 한·영 번역·대조, WebSocket 게이트웨이 및 stdio MCP 서버를 제공하는 툴킷입니다. `v0.2.3` 기준 오프라인 단위·표준 적합성 테스트 **`81/81 OK`**, FFmpeg `MKV`/`MP4`/`WebM` 왕복 **`4/4`** 보존이 검증되었으며, 사람 NLE 시청각 검수 및 외부 실사용 관측은 **`0`건**으로 구분해 공개합니다.

## License
MIT License. See [LICENSE](LICENSE).

<!-- mcp-name: io.github.Hskim-droid/live-caption-pack -->
