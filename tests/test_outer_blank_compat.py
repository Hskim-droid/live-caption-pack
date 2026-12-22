import unittest

from caption_pack.subtitles import parse


SRT = "7\n00:00:00,090 --> 00:00:03,010\n첫 줄  \n둘째 줄\n\n13\n00:00:03,010 --> 00:00:05,100\n  본문 앞 공백\n"
VTT = "WEBVTT\n\ncue-a\n00:00.090 --> 00:03.010\nHello  \n\ncue-b\n00:03.010 --> 00:05.100\n  Next\n"


class OuterBlankCompatibilityTest(unittest.TestCase):
    def test_srt_bom_crlf_outer_blank_lines_preserve_event_values(self):
        source = "\ufeff\r\n\r\n" + SRT.replace("\n", "\r\n") + "\r\n\r\n"
        snapshot = source
        events, labels = parse(source, "demo", "ko")
        self.assertEqual(source, snapshot)
        self.assertEqual(labels, ["7", "13"])
        self.assertEqual([(e.t0, e.t1) for e in events], [(0.09, 3.01), (3.01, 5.1)])
        self.assertEqual([e.text for e in events], ["첫 줄  \n둘째 줄", "  본문 앞 공백"])

    def test_vtt_bom_crlf_trailing_empty_lines_preserve_identifiers_and_times(self):
        source = "\ufeff" + VTT.replace("\n", "\r\n") + "\r\n\r\n"
        snapshot = source
        events, labels = parse(source, "demo", "en")
        self.assertEqual(source, snapshot)
        self.assertEqual(labels, ["cue-a", "cue-b"])
        self.assertEqual([(e.t0, e.t1) for e in events], [(0.09, 3.01), (3.01, 5.1)])
        self.assertEqual([e.text for e in events], ["Hello  ", "  Next"])

    def test_vtt_header_must_remain_first(self):
        for source in ("\n" + VTT, "\ufeff\r\n" + VTT, "\n\ufeff" + SRT,
                       "\ufeff\ufeff" + SRT, "\n \n" + SRT, "\r" + SRT):
            with self.assertRaises(ValueError):
                parse(source, "demo", "ko")

    def test_interior_blank_line_still_rejected(self):
        with self.assertRaises(ValueError):
            parse("\n" + SRT.replace("둘째 줄", "둘째 줄\n\n추가") + "\n", "demo", "ko")

    def test_format_confusion_and_malformed_cues_still_rejected(self):
        invalid = (
            "\nWEBVTTX\n\n00:00.090 --> 00:03.010\nA\n",  # not a VTT header; invalid SRT number
            "\nWEBVTT\n\n00:00:00,090 --> 00:00:03,010\nA\n",  # SRT timing in VTT
            "\n7\n00:00.090 --> 00:03.010\nA\n",  # VTT timing in SRT
            "\n7\n00:00:00,090 --> 00:00:03,010\n\n",  # missing cue body
            "\n7\n00:00:00,090 --> 00:00:03,010\nA\n\n7\n00:00:03,010 --> 00:00:05,100\nB\n",  # duplicate ID
        )
        for source in invalid:
            with self.subTest(source=source[:16]), self.assertRaises(ValueError):
                parse(source, "demo", "ko")
