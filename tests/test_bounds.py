import unittest

from caption_pack.bounds import warnings


class BoundaryWarningTest(unittest.TestCase):
    def test_wrong_strictness_is_warned(self):
        self.assertEqual(warnings("under two lines", "두 줄 이하"), ("boundary",))
        self.assertEqual(warnings("at least 5 seconds", "5초 초과"), ("boundary",))
        self.assertEqual(warnings("2분 이상", "under 2 minutes"), ("boundary",))

    def test_equivalent_strictness_is_silent(self):
        self.assertEqual(warnings("under two lines", "두 줄 미만"), ())
        self.assertEqual(warnings("no more than 2 seconds", "2초 이하"), ())
        self.assertEqual(warnings(">= 3 kg", "3킬로그램 이상"), ())
        self.assertEqual(warnings("no more than 2 seconds", "2초 미만"), ("boundary",))
        self.assertEqual(warnings("no less than 2 seconds", "2초 초과"), ("boundary",))

    def test_normal_speech_and_incomplete_pairs_are_silent(self):
        self.assertEqual(warnings("two lines appear after 3 seconds", "두 줄이 3초 뒤 표시됩니다"), ())
        self.assertEqual(warnings("under two lines", "두 줄로 표시합니다"), ())
        self.assertEqual(warnings("under two lines", "세 줄 이하"), ())

    def test_multiple_or_compound_quantities_are_silent(self):
        self.assertEqual(warnings("under 2 seconds and over 1 second", "1초 초과 2초 이하"), ())
        self.assertEqual(warnings("under 2 lines and under 3 lines", "2줄 이하"), ())

    def test_boundaries_and_units_are_not_partially_matched(self):
        self.assertEqual(warnings("under 5%", "5퍼센트 이하"), ("boundary",))
        self.assertEqual(warnings("under\ntwo lines", "두 줄 이하로"), ("boundary",))
        self.assertEqual(warnings("<2 s", "2초 이하"), ("boundary",))
        self.assertEqual(warnings("<12 lines", "12줄 이하"), ("boundary",))
        self.assertEqual(warnings("not less than 2 seconds", "2초 이상"), ())

    def test_signed_decimal_and_long_values_are_conservative(self):
        self.assertEqual(warnings("under -1.5 seconds", "-1.5초 이하"), ("boundary",))
        self.assertEqual(warnings("under 12345678901234567890 seconds", "12345678901234567890초 이하"), ())
        self.assertEqual(warnings("under 2 seconds", "2secondship 이하"), ())
        self.assertEqual(warnings("under 2 Kg", "2킬로그램 이하"), ())


    def test_spelled_boundary_in_a_real_cue(self):
        from caption_pack.review import flags
        en = "Please keep the captions under two lines."
        self.assertEqual(flags(en, "캡션은 두 줄 이하로\n유지해 주세요.", {}).count("boundary"), 1)
        self.assertNotIn("boundary", flags(en, "두 줄 미만으로 자막을 유지하세요.", {}))
        self.assertEqual(warnings("not\nless than two seconds", "두 초 이상"), ())
        self.assertEqual(warnings("under two lines", "열두 줄 이하"), ())
        self.assertEqual(warnings("under 2 lines", "12줄 이하"), ())
        self.assertEqual(warnings("under two lines", "두 줄 이하"), ("boundary",))


class ProjectUpgradeTest(unittest.TestCase):
    def legacy(self):
        from caption_pack.project import Project
        old = Project.parse("1\n00:00:00,000 --> 00:00:03,000\nUnder two lines\n\n2\n00:00:04,000 --> 00:00:08,000\nThank you.\n","en","ko")
        old = old.edit(1, target="두 줄 이하").edit(2,target="감사합니다.")
        def build(rows):
            return Project._build(old.events,old.labels,"ko",{}, {r["event"]["seg"]:r for r in rows},_prior_rules=True)
        previous = build(old.rows)
        return build([dict(r,approval=r["receipt"]) for r in previous.rows]).json()

    def test_open_resets_only_changed_warning(self):
        from caption_pack.project import Project, transform
        original = self.legacy()
        msg = transform({"op":"open", "project":original})
        self.assertIs(msg["updated_checks"],True)
        current = Project.load(msg["project"])
        self.assertEqual([r["checked"] for r in current.rows], [False,True])
        self.assertEqual(current.rows[1], original["rows"][1])
        self.assertEqual(original["rows"][0]["target"],current.rows[0]["target"])
        self.assertIn("boundary",current.rows[0]["issues"])
        self.assertTrue(original["rows"][0]["checked"])
        with self.assertRaises(ValueError): current.export("vtt","reviewed")
        with self.assertRaises(ValueError): current.check(1)
        with self.assertRaises(ValueError):
            transform({"op":"review","project":original,"expect":original["stamp"],"seg":1,"acknowledge":True})
        ok=current.edit(1,target="두 줄 미만").check(1,acknowledge=True)
        self.assertNotIn("boundary",ok.rows[0]["issues"])
        self.assertTrue(Project.load(ok.json()).export("vtt","reviewed").startswith("WEBVTT"))

    def test_legacy_validation_cannot_repair_tampering(self):
        from caption_pack.project import Project
        for key, value in [("checked",False),("target","두 줄 미만"),("receipt","0"*64),("issues",["missing"])]:
            with self.subTest(key=key):
                data=self.legacy()
                data["rows"][0][key]=value
                with self.assertRaises(ValueError): Project.load(data)
        data=self.legacy()
        data["stamp"]="0"*64
        with self.assertRaises(ValueError): Project.load(data)


if __name__ == "__main__":
    unittest.main()
