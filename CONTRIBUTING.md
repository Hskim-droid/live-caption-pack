# Contributing

Thank you for contributing to `live-caption-pack` (`openbox-translate`).

## Rules
- Never commit personal recordings, private meeting transcripts, API keys, tokens, or local absolute paths.
- Keep zero required runtime dependencies in the core package (`caption_pack/`). Optional tools belong under `[project.optional-dependencies]`.
- Distinguish mechanical round-trip verification (FFmpeg/ffprobe) from human audio/visual review in PR descriptions.

## Verification before PR
```bash
python3 -B -m unittest discover -s tests -p "test_*.py"
python3 -B -m caption_pack inspect examples/meeting.srt --src en --terms examples/terms.json
```
