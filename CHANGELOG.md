# Changelog

## [0.2.3] - 2026-12-25
### Changed
- Rewrote `README.md` with English-first external developer framing, peer tool comparison table, CI/license badges, honest `human_nle_review=0` / `external_observed=0` disclosure, and concise Korean summary.
- Updated `pyproject.toml`, `server.json`, and `SHA256SUMS` after merging dependency updates (`81/81` offline tests passing).
- Enabled GitHub Pages and Discussions for public documentation and feedback.

## [0.2.2] - 2026-12-24
### Added
- Real local dogfooding baseline: CLI `inspect`/`export` (reviewed SRT & WebVTT), automatic review invalidation on target edit, and FFmpeg/ffprobe container round-trip verification (`MKV/subrip`, `MP4/mov_text`, `WebM/webvtt`, 4/4 cues each).
- Community governance files (`CONTRIBUTING.md`, `SECURITY.md`, issue template) and updated `SHA256SUMS`.

### Fixed
- Documentation quickstart now uses `python3 -B -m caption_pack` (invoking `__main__.py`) instead of `caption_pack.cli`.

## [0.2.1] - 2026-12-23
### Added
- Initial public MIT release of offline-first subtitle compatibility & local KO/EN translation toolkit.
