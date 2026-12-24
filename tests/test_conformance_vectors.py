"""W3C WebVTT and SRT conformance edge-case vectors for offline round-trip safety."""
import unittest

from caption_pack.project import Project
from caption_pack.subtitles import dump, parse


class ConformanceVectorsTest(unittest.TestCase):
    def test_srt_bom_crlf_and_outer_blank_lines(self):
        raw = (
            "\ufeff\r\n"
            "1\r\n"
            "00:00:00,250 --> 00:00:02,750\r\n"
            "Line one with 145.3 ms.\r\n"
            "Line two stays intact.\r\n"
            "\r\n"
            "2\r\n"
            "00:00:03,000 --> 00:00:05,500\r\n"
            "Do not drop 239 rows.\r\n"
        )
        events, labels = parse(raw, "vec", "en")
        self.assertEqual(labels, ["1", "2"])
        self.assertEqual(len(events), 2)
        self.assertIn("\n", events[0].text)
        out = dump(events, labels, "srt")
        reparsed, reparsed_labels = parse(out, "vec", "en")
        self.assertEqual(reparsed_labels, labels)
        self.assertEqual([e.text for e in reparsed], [e.text for e in events])
        self.assertEqual([round(e.t0 * 1000) for e in reparsed], [250, 3000])

    def test_webvtt_bom_crlf_labels_and_entities(self):
        raw = (
            "\ufeffWEBVTT\r\n"
            "\r\n"
            "intro-1\r\n"
            "00:00.500 --> 00:03.250\r\n"
            "Error &lt; 1% &amp; latency &gt; 0 ms\r\n"
            "\r\n"
            "outro-2\r\n"
            "00:00:04.000 --> 00:00:06.500\r\n"
            "Check original table unchanged.\r\n"
        )
        events, labels = parse(raw, "vec", "en")
        self.assertEqual(labels, ["intro-1", "outro-2"])
        self.assertEqual(events[0].text, "Error < 1% & latency > 0 ms")
        exported = dump(events, labels, "vtt")
        again, again_labels = parse(exported, "vec", "en")
        self.assertEqual(again_labels, labels)
        self.assertEqual([e.text for e in again], [e.text for e in events])

    def test_rejects_duplicate_cue_id_and_raw_vtt_markup(self):
        dup = (
            "WEBVTT\n\n"
            "c1\n00:00:00.000 --> 00:00:01.000\nFirst\n\n"
            "c1\n00:00:01.500 --> 00:00:02.500\nSecond\n"
        )
        with self.assertRaises(ValueError):
            parse(dup, "vec", "en")

        markup = "WEBVTT\n\n00:00:00.000 --> 00:00:01.000\n<v Speaker>Hello</v>\n"
        with self.assertRaises(ValueError):
            parse(markup, "vec", "en")

    def test_bilingual_project_review_invalidation_and_export_roundtrip(self):
        raw = (
            "1\n00:00:00,500 --> 00:00:03,000\n"
            "We did not drop any rows from 239 items.\n"
        )
        p = Project.parse(raw, "en", "ko")
        seg = p.rows[0]["event"]["seg"]
        p = p.edit(seg, target="239개 항목에서 행을 누락하지 않았습니다.")
        p = p.check(seg, acknowledge=True)
        self.assertTrue(p.rows[0]["checked"])
        p = p.edit(seg, target="239개 항목에서 단 한 행도 누락하지 않았습니다.")
        self.assertFalse(p.rows[0]["checked"])
        p = p.check(seg, acknowledge=True)
        vtt = p.export("vtt", "reviewed")
        srt = p.export("srt", "reviewed")
        self.assertTrue(vtt.startswith("WEBVTT\n\n"))
        self.assertIn("239개 항목", srt)


if __name__ == "__main__":
    unittest.main()
