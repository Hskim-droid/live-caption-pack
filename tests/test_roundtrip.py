"""UI JSON number normalization, version collisions and character retention."""
import json
import unittest

from caption_pack.project import Project, encode, from_events, screen, strict_json
from caption_pack.segments import SegmentEvent,Word
from caption_pack.review import flags


class TransportTest(unittest.TestCase):
    def setUp(self):
        self.p=from_events([SegmentEvent("demo",1,1,"final",0.0,5.0,"회의",words=(Word("회의",0.0,1.0,1.0),))],"en").edit(1,target="Meeting").check(1)

    def test_integral_seconds_from_browser(self):
        # JSON.stringify writes number-valued 5.0 as 5.
        data=json.loads(json.dumps(self.p.json()),parse_float=lambda n:int(float(n)) if float(n).is_integer() else float(n))
        self.assertEqual(Project.load(data).stamp,self.p.stamp)
        self.assertEqual(Project.load(data).export("vtt","reviewed"),self.p.export("vtt","reviewed"))

    def test_different_seconds_revision_and_word_confidence(self):
        for key,v in (("rev",2),("t1",5.001),("speaker","Other"),("state","edited"),("lang","en"),("seg",True)):
            x=self.p.json()
            x["rows"][0]["event"][key]=v
            with self.subTest(key=key),self.assertRaises(ValueError):
                Project.load(x)
        x=self.p.json()
        x["rows"][0]["event"]["words"][0]["p"]=0.99
        with self.assertRaises(ValueError):Project.load(x)

    def test_duplicate_object_keys(self):
        for text in ['{"op":"open","op":"review"}','{"value":NaN}','{"a":1e309}',"["*1500 +"]"*1500]:
            with self.assertRaises(ValueError):strict_json(text)

    def test_linebreak_preserves_sentence(self):
        for text in ("The meeting starts tomorrow at 10:30 as planned.", "A"*78, "한글에서도 글자 수가 길어지는 경우가 있어요.",
                     "a  b\nc","long "*17, "Alpine\nNorth", "12:00–12:10 – panel", "🎤🎤 🎙   🎧"):
            for lang in ("en","ko"):
                out=screen(text,lang)
                self.assertEqual(out.replace("\n"," "),text.replace("\n"," "))
                self.assertEqual(screen(out,lang),out)

    def test_new_warning_cases(self):
        for a,b,code in [
            ("Use take 03B.","테이크 03을 사용하세요.","identifier"),
            ("예산은 1,200만 원 이하입니다.","The budget is at most 1,200,000 won.","amount"),
            ("Please check before export.","전송 전 확인해 주세요.","domain"),
            ("Caption line two is early.","해설 문구 두 번째가 먼저 나옵니다.","domain"),
            ("Only change the title.","제목을 바꾸세요.","scope"),
            ("다음 조건은 3건 이하입니다.","At most 3 cases.","")]:
            with self.subTest(a=a):
                if code:self.assertIn(code,flags(a,b,{}))
                else:self.assertNotIn("boundary",flags(a,b,{}))
