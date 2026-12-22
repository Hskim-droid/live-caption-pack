import unittest
from caption_pack.review import flags
from caption_pack.project import Project


class KoreanNegation(unittest.TestCase):
    def test_auxiliary(self):
        for source in ("설정하지 못했어요.", "설정하지 못했을 때", "설정하지못합니다.",
                       "설정하지 못한 항목", "설정하지 못할 항목", "설정하지 못해요.", "설정하지\n못해요."):
            for a,b in [(source,"I couldn't set it."),("I couldn't set it.",source)]:
                self.assertNotIn("negation",flags(a,b,{}))
                self.assertIn("negation",flags(source,"I set it.",{}))
        for source in ("잘못했어요.", "연못에 갔어요.", "못을 박았어요."):
            self.assertIn("negation",flags(source,"I couldn't.",{}))
            self.assertNotIn("negation",flags(source,"I made a mistake.",{}))

    def test_legacy_review_renewal(self):
        raw="1\n00:00:00,000 --> 00:00:06,000\n설정하지 못했어요.\n\n2\n00:00:07,000 --> 00:00:11,000\n감사합니다.\n"
        p=Project.parse(raw,"ko","en").edit(1,target="I set it.").edit(2,target="Thank you.")
        def previous(rows):
            return Project._build(p.events,p.labels,"en",{}, {r["event"]["seg"]:r for r in rows},_prior_rules="v12")
        draft=previous(p.rows)
        old=previous([dict(r,approval=r["receipt"])for r in draft.rows]).json()
        self.assertNotIn("negation",old["rows"][0]["issues"])
        renewed=Project.load(old)
        self.assertIn("negation",renewed.rows[0]["issues"])
        self.assertFalse(renewed.rows[0]["checked"])
        self.assertEqual(renewed.rows[1],old["rows"][1])
        with self.assertRaises(ValueError): renewed.export("srt","reviewed")
        old["rows"][0]["target"]="I revised it."
        with self.assertRaises(ValueError): Project.load(old)
