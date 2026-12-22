"""Text-only examples cover state changes and common file errors."""
import json
import unittest

from caption_pack.local_mt import Candidate
from caption_pack.segments import SegmentEvent
from caption_pack.subtitles import parse, dump
from caption_pack.review import flags, glossary
from caption_pack.project import Project, from_events, transform

SRT = """8
00:00:00,000 --> 00:00:04,125
회의는 10:30에 시작합니다.

11
00:00:04,125 --> 00:00:07,255
자막 시간을
확인하세요.
"""
EN1 = "The meeting starts at 10:30."
EN2 = "Check the caption timing."


class SubtitlesTest(unittest.TestCase):
    def test_formats(self):
        text="\ufeff"+SRT.replace("\n","\r\n")
        rows,ids=parse(text,"test","ko")
        self.assertEqual(ids,["8","11"])
        self.assertEqual([e.seg for e in rows],[8,11])
        self.assertEqual(dump(rows,ids,"srt").rstrip(), SRT.rstrip())
        for fmt in ("srt","vtt"):
            again,keys=parse(dump(rows,ids,fmt),"test","ko")
            self.assertEqual(again,rows)
            self.assertEqual(keys,ids)

    def test_vtt_ids(self):
        raw="WEBVTT\n\nspeaker-a\n00:00.000 --> 00:02.050\nA &amp; B\n\n00:02.050 --> 00:03.000\n다음\n"
        events,ids=parse(raw,"test","ko")
        self.assertEqual(ids,["speaker-a",None])
        self.assertEqual(events[0].text,"A & B")
        self.assertEqual(parse(dump(events,ids,"vtt"),"test","ko"),(events,ids))
        with self.assertRaises(ValueError):
            dump(events,ids,"srt")

    def test_malformed(self):
        for raw in ("", "WEBVTT\n\nNOTE\nok", SRT.replace("11\n","8\n"), SRT.replace("00:04,125","60:04,125"),
                    SRT.replace(",000",",9999"), SRT.replace(",000",",00"), SRT.replace("\n\n","\n"),
                    SRT.replace("10:30","<i>10:30</i>"), SRT.replace("00:00:04,125","00:00:00,000"),
                    SRT.replace("00:00:04,125","00:00:04,125 align:start"), SRT.replace("회의","회의\u0000"),
                    SRT.replace("8\n","0\n",1), SRT + "\n12\n", SRT.replace("11\n","01\n")):
            with self.subTest(raw=raw[:40]), self.assertRaises(ValueError):
                parse(raw,"test","ko")


class Engine:
    name = "fixture"
    privacy = "local"
    profile = {"engine":"fixture", "version":"1"}
    def render_pair(self,text,src,dst,terms):
        return Candidate(EN1 if "10:30" in text else EN2)


class ReviewTest(unittest.TestCase):
    def setUp(self):
        self.p = Project.parse(SRT,"ko","en","session")
        self.fake=Engine()

    def test_batch_selection_and_receipts(self):
        base=dict(op="translate",expect=self.p.stamp,project=self.p.json())
        result=transform(dict(base,segments=[8,11]),self.fake)
        target=self.p.translate(self.fake,8).translate(self.fake,11)
        self.assertEqual(result["project"],target.json())
        kept=target.check(8)
        with self.assertRaises(ValueError):
            kept.translate(self.fake,segments=[8])
        replacement=kept.translate(self.fake,segments=[8],overwrite=True)
        self.assertFalse(replacement.rows[0]["checked"])
        self.assertEqual(replacement.rows[1],kept.rows[1])

    def test_batch_selection_guard(self):
        for bad in [dict(segments=[8,8]),dict(segments=[8,9]),dict(segments=[8],seg=11),
                    dict(segments=[8],overwrite="no"),dict(segments=[]),dict(seg=None),
                    dict(segments=list(range(9))),dict(segments=[True]),dict(segments=None),
                    dict(segments="8"),dict(overwrite=True)]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                transform(dict(op="translate",expect=self.p.stamp,project=self.p.json(),**bad),self.fake)

    def test_failed_batch_never_partially_replaces_a_prior_review(self):
        class Missing(Engine):
            def render_pair(self,text,src,dst,terms):
                return Candidate(EN1 if "10:30"in text else "")
        approved=self.p.translate(self.fake).check(8).check(11)
        baseline=approved.json()
        with self.assertRaises(ValueError):
            approved.translate(Missing(),segments=[8,11],overwrite=True)
        self.assertEqual(baseline,approved.json())

    def test_protected(self):
        for a,b,tag in [
            ("10:30에 봐요.","See you at 10:13.","number"),
            ("-30% 입니다.","It's 30%.","number"),
            ("30초","30 minutes","unit"),
            ("비용은 10 USD입니다.","The cost is 10 EUR.","unit"),
            ("1.5초 미만","At most 1.5 seconds","boundary"),
            ("Keep the delay below 1.5 seconds.","지연은 1.5초 이하로 유지하세요.","boundary"),
            ("Do not export.","내보내세요.","negation"),
            ("Send if ready.","준비했습니다.","condition"),
            ("Hi {user_id}.","안녕.","placeholder"),
            ("Orion을 열어 주세요.","Open the file.","name")]:
            with self.subTest(a=a):
                self.assertIn(tag, flags(a,b,{}))
        self.assertNotIn("boundary",flags("1.5초 미만","Under 1.5 seconds",{}))

    def test_glossary(self):
        for v in ({"":"test"},{"a":1},{"a\nb":"b"},{"a":"b","Ａ":"c"}):
            with self.assertRaises(ValueError):
                glossary(v)
        self.assertIn("term",flags("자막","a subtitle",{"자막":"caption"}))
        self.assertNotIn("term",flags("노트","a note",{"자막":"caption"}))

    def test_approval(self):
        with self.assertRaises(ValueError):self.p.export("srt","draft")
        a=self.p.translate(self.fake)
        self.assertIn(EN1,a.export("srt","draft"))
        with self.assertRaises(ValueError):a.export("srt","reviewed")
        b=a.check(8).check(11)
        self.assertIn(EN2,b.export("vtt","reviewed"))
        self.assertEqual(Project.load(b.json()).json(),b.json())
        self.assertIn("회의",b.export("srt","source"))
        self.assertNotIn(EN1,b.export("srt","source"))
        c=b.edit(8,target="The meeting starts at 12:00.")
        self.assertFalse(c.rows[0]["checked"])
        self.assertTrue(c.rows[1]["checked"])
        with self.assertRaises(ValueError): c.check(8)

    def test_stale(self):
        ready=self.p.translate(self.fake).check(8).check(11)
        x=ready.edit(8,source="내일 시작합니다.")
        self.assertFalse(x.rows[0]["target"])
        self.assertEqual(x.rows[0]["event"]["rev"],2)
        with self.assertRaises(ValueError): x.export("srt","draft")
        self.assertTrue(x.rows[1]["checked"])
        y=ready.terms({"자막":"caption"})
        self.assertTrue(y.rows[0]["checked"])
        self.assertFalse(y.rows[1]["target"])
        with self.assertRaises(ValueError):y.export("srt","draft")
        old=ready.json()
        old["rows"][1]["event"]["t0"]=4.5
        with self.assertRaises(ValueError): Project.load(old)
        with self.assertRaises(ValueError):
            transform({"op":"edit","project":x.json(),"expect":ready.stamp,"seg":8,"target":"Before"})
        self.assertEqual(ready.stamp,ready.terms({}).stamp)

    def test_late(self):
        with self.assertRaises(ValueError):
            from_events([SegmentEvent("session",2,1,"partial",0.,1.,"미완성")],"en")
        with self.assertRaises(ValueError): self.p.translate(None)
        with self.assertRaises(ValueError): self.p.translate(type("Cloud",(),{"privacy":"cloud"})())
        with self.assertRaises(ValueError): Project.parse(SRT,"ko","ja","session")
