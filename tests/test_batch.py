import tempfile
import unittest
from pathlib import Path

from benchmark.pilot import Observation, assess
from caption_pack.adapters import SessionConfig
from caption_pack.metrics import cer, flip_rate, latency_summary
from caption_pack.mlx_batch import MlxWhisperBatch
from caption_pack.segments import SegmentEvent


class BatchBackendTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.model = root / "model"
        self.model.mkdir()
        self.audio = root / "input.wav"
        self.audio.write_bytes(b"not audio")
        self.cfg = SessionConfig("demo1", glossary=("OpenBox",))

    def tearDown(self):
        self.temp.cleanup()

    def test_rejection_happens_before_transcriber(self):
        used = []
        backend = MlxWhisperBatch(self.model, lambda *a, **k: used.append(1))
        with self.assertRaises(ValueError):
            backend.transcribe(self.audio, SessionConfig("demo2", privacy="cloud"))
        with self.assertRaises(ValueError):
            backend.transcribe(self.model / "missing.wav", self.cfg)
        self.assertEqual(used, [])

    def test_final_events_words_and_silence_filter(self):
        def fake(*args, **kwargs):
            self.assertEqual(kwargs["language"], "ko")
            return {"language": "ko", "segments": [
                {"text": " ", "start": 0, "end": 1},
                {"text": "제거", "start": 0, "end": 1, "no_speech_prob": .9},
                {"text": " 안녕하세요 ", "start": 1, "end": 2,
                 "words": [{"word": "안녕", "start": 1, "end": 1.4, "probability": .9},
                           {"word": "나쁜시간", "start": 0, "end": 2}]},
            ]}
        with self.assertWarnsRegex(UserWarning,"word times"):
            result = MlxWhisperBatch(self.model, fake).transcribe(self.audio, self.cfg)
        self.assertEqual(len(result), 1)
        self.assertEqual((result[0].session, result[0].seg, result[0].rev, result[0].state), ("demo1", 1, 1, "final"))
        self.assertEqual([word.w for word in result[0].words], ["안녕"])


    def test_malformed_speech_never_disappears(self):
        ok = dict(start=0.,end=1.,text="첫 문장")
        for bad in ({"text":"숨겨진 문장"},dict(ok,start=True),dict(ok,end=0.),dict(ok,text=None),
                    dict(ok,no_speech_prob=float("nan")),{"no_speech_prob":100},None):
            backend = MlxWhisperBatch(self.model,lambda *a,**k:{"segments":[ok,bad]})
            with self.assertRaises(ValueError):
                backend.transcribe(self.audio,self.cfg)

    def test_removed_directory(self):
        used = []
        backend = MlxWhisperBatch(self.model,lambda *a,**k:used.append(1))
        self.model.rmdir()
        with self.assertRaises(ValueError):
            backend.transcribe(self.audio,self.cfg)
        self.assertFalse(used)


class MetricsTest(unittest.TestCase):
    def test_reference_and_latency_boundaries(self):
        self.assertIsNone(cer(None, "문장"))
        self.assertEqual(cer("안녕하세요.", "안녕 하세요"), 0.0)
        self.assertEqual(flip_rate(["가", "가나", "가다"]), .5)
        self.assertIsNone(flip_rate(["가"])); self.assertEqual(latency_summary([9, 1, 3]), {"unit": "us", "count": 3, "p50": 3, "p95": 9})

    def test_pilot_keeps_reference_absence_explicit(self):
        event = SegmentEvent("demo3", 1, 1, "final", 0, 1, "테스트")
        report = assess([Observation("synthetic-1", "meeting", ["테", "테스트"], event, 1200),
                         Observation("synthetic-2", "event", ["오류", "오류"], event, 2200, "테스트")])
        self.assertEqual(report["reference_count"], 1)
        self.assertIsNone(report["rows"][0]["cer"])
        self.assertEqual(report["first_text_latency"]["p95"], 2200)
