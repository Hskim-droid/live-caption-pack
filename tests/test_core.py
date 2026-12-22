import unittest

from caption_pack.adapters import AdapterRouter, FakeBackend, SessionConfig
from caption_pack.export import to_srt, to_vtt
from caption_pack.layout import LayoutConfig, wrap_segment, layout_cues
from caption_pack.segments import SegmentEvent, SegmentStore
from caption_pack.stabilize import LocalAgreementStabilizer


def ev(seg=1, rev=1, state="final", text="회의를 시작합니다", t0=0.0, t1=2.0):
    return SegmentEvent(
        session="s1", seg=seg, rev=rev, state=state, t0=t0, t1=t1, text=text
    )


class SegmentStoreTest(unittest.TestCase):
    def test_rev_overwrite_and_stale_rejected(self):
        store = SegmentStore()
        store.put(ev(rev=1, state="partial", text="회의"))
        store.put(ev(rev=2, state="final", text="회의를 시작합니다"))
        store.put(ev(rev=1, state="partial", text="낡은 부분"))
        got = store.get("s1", 1)
        self.assertEqual(got.text, "회의를 시작합니다")
        self.assertEqual(got.rev, 2)

    def test_finals_only(self):
        store = SegmentStore()
        store.put(ev(seg=1, state="partial"))
        store.put(ev(seg=2, state="final"))
        self.assertEqual([e.seg for e in store.finals("s1")], [2])

    def test_invalid_state_rejected(self):
        with self.assertRaises(ValueError):
            ev(state="weird")


class StabilizerTest(unittest.TestCase):
    def test_committed_prefix_grows_and_never_shrinks(self):
        st = LocalAgreementStabilizer()
        st.push_partial(1, "회의를 시작")
        committed, tail = st.push_partial(1, "회의를 시작합니다")
        self.assertEqual(committed, "회의를")
        self.assertEqual(tail, " 시작합니다")
        committed2, _ = st.push_partial(1, "회의를 다시")
        self.assertEqual(committed2, "회의를")


class LayoutTest(unittest.TestCase):
    def test_wrap_respects_lines_and_cps(self):
        long = ev(text="오늘 회의에서는 실시간 자막 파일의 정확도를 측정하고 결과를 공유하겠습니다", t1=4.0)
        cfg = LayoutConfig(chars_per_line=16, max_lines=2, cps=15.0)
        with self.assertRaisesRegex(ValueError, "pagination"):
            wrap_segment(long, cfg)
        pages = layout_cues(long, cfg)
        self.assertGreater(len(pages), 1)
        self.assertEqual(pages[0].start_ms, 0)
        self.assertEqual(pages[-1].end_ms, 4000)
        self.assertTrue(all(a.end_ms == b.start_ms for a,b in zip(pages, pages[1:])))
        self.assertEqual(" ".join(s for p in pages for s in p.lines), long.text)
        for page in pages:
            self.assertLessEqual(len(page.lines), 2)
            self.assertLessEqual(page.cps, cfg.cps)
            for line in page.lines:
                self.assertLessEqual(len(line), 16)

    def test_empty_text(self):
        self.assertEqual(wrap_segment(ev(text="")), [])


class ExportTest(unittest.TestCase):
    def test_srt_and_vtt_finals_only(self):
        store = SegmentStore()
        store.put(ev(seg=1, state="partial", text="부분"))
        store.put(ev(seg=2, state="final", text="확정 문장", t0=2.0, t1=4.5))
        srt = to_srt(store.list("s1"))
        self.assertIn("확정 문장", srt)
        self.assertIn("00:00:02,000 --> 00:00:04,500", srt)
        self.assertNotIn("부분", srt)
        vtt = to_vtt(store.list("s1"))
        self.assertTrue(vtt.startswith("WEBVTT"))
        self.assertIn("00:00:02.000 --> 00:00:04.500", vtt)


class AdapterTest(unittest.TestCase):
    def test_router_local_never_falls_back_to_cloud(self):
        router = AdapterRouter()
        router.register_cloud("ko", FakeBackend(name="cloud"))
        with self.assertRaises(LookupError):
            router.pick(SessionConfig(session="s1", lang="ko", privacy="local"))

    def test_fake_backend_emits_partial_then_final(self):
        got = []
        backend = FakeBackend(script=["안녕하세요"], emit=got.append)
        backend.start_session(SessionConfig(session="s1"))
        backend.push_audio(b"\x00\x00")
        self.assertEqual([e.state for e in got], ["partial", "final"])


if __name__ == "__main__":
    unittest.main()
