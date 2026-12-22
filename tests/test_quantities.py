import copy,unittest
from caption_pack.review import flags
from caption_pack.project import Project, transform

class QuantityTest(unittest.TestCase):
    def test_index_confusion(self):
        for ko,en in [
            ("검토본 5쪽과 한글 5쪽 대조","Compare review page 5 against Korean page 5."),
            ("맥에서 143874단계 검증","Verification at step 143874 on Mac."),
            ("총 143,874단계","See step 143874."),("제5쪽","5 pages"),
            ("제 12 단계","12 steps"),("총 5페이지","Page #5"),
            ("총 5쪽, 총 5쪽","5 pages, page 5"),
            ("총 5 단계","STEP\n5"),("5쪽 분량","5th page"),
            ("제3쪽과 제4쪽","3-page and 4-page")]:
            for left,right in [(ko,en),(en,ko)]:
                with self.subTest(left=left):self.assertIn('quantity_role',flags(left,right,{}))
    def test_clear_and_unrelated(self):
        for ko,en in [("제5쪽","page 5"),("5쪽 참조","See page 5."),("5쪽 분량","5 pages"),
                      ("총 5쪽","a 5-page file"),("5쪽에서","on page 5"),("5단계에서","at step 5"),
                      ("총 143874단계","143,874 steps"),("5쪽을 확인하세요.","check page 5."),
                      ("총 15쪽","page 5"),("5줄","page 5"),("5초 이상","at least 5 seconds"),
                      ("14쪽","4th page"),("제5쪽, 총 5쪽","page 5, 5 pages"),
                      ("7단계","version 1.7 steps"),("제5단계","Step 5"),("제5단계","phase 5"),
                      ("5단계","5 steps"),("5페이지 분량","webpage 5")]:
            with self.subTest(left=ko):self.assertNotIn('quantity_role',flags(ko,en,{}))
    def test_translation_limits(self):
        self.assertNotIn('boundary',flags('10초 초과','It has exceeded 10 seconds.',{}))
        self.assertIn('boundary',flags('10초 이상','It has exceeded 10 seconds.',{}))
        self.assertIn('boundary',flags('10초 이상','It is more than 10 seconds.',{}))
        self.assertIn('boundary',flags('10초 초과','At least 10 seconds.',{}))
        self.assertNotIn('boundary',flags('10초 이하','It did not exceed 10 seconds.',{}))
    def test_composed_order(self):
        for ko,en in [('10초보다 작거나 같다','less than 10 seconds'),('10초보다 크거나 같다','more than 10 seconds'),('10초와 같거나 작다','under 10 seconds'),('10초와 같거나 크다','over 10 seconds')]:
            self.assertIn('boundary',flags(ko,en,{}))
        for ko,en in [('10초보다 작거나 같다','at most 10 seconds'),('10초보다 크거나 같다','at least 10 seconds'),('10초와 같거나 작다','10 seconds or less'),('10초와 같거나 크다','10 seconds or more')]:
            self.assertNotIn('boundary',flags(ko,en,{}))
    def test_disagreement(self):
        for ko,en in [('유료 실행 보류','Paid run approved.'),('미병합','The PR was merged.'),('입력값 미확정','Input confirmed.'),('제출 보류','Submission completed.'),('제출 보류','Submission was rejected.'),('승인 보류','The request was denied.'),('제출 보류','Submission canceled.'),('신청 보류','Application cancelled.')]:
            for a,b in ((ko,en),(en,ko)):self.assertIn('status',flags(a,b,{}))
        for ko,en in [('유료 실행 보류','Keep paid execution pending.'),('미병합','Two PRs are not merged.'),('미병합','Both are unmerged.'),('제출 보류','Submission not yet approved.'),('승인','approved'),('제출 보류','Submission not rejected.'),('제출 보류','Submission is pending.'),('제출 보류','pending approval'),('자료 미확정','Unconfirmed.')]:
            self.assertNotIn('status',flags(ko,en,{}))
    def old(self):
        raw='1\n00:00:00,000 --> 00:00:06,000\n총 5쪽\n\n2\n00:00:07,000 --> 00:00:11,000\n감사합니다.\n'
        p=Project.parse(raw,'ko','en').edit(1,target='Page 5').edit(2,target='Thank you.')
        def build(rows):
            return Project._build(p.events,p.labels,'en',{}, {r['event']['seg']:r for r in rows},_prior_rules='v05')
        before=build(p.rows)
        return build([dict(row,approval=row['receipt'])for row in before.rows]).json()
    def test_migrate_only_affected(self):
        prior=self.old()
        msg=transform({'op':'open','project':prior})
        self.assertTrue(msg['updated_checks'])
        n=Project.load(msg['project'])
        self.assertIn('quantity_role',n.rows[0]['issues'])
        self.assertFalse(n.rows[0]['checked'])
        self.assertEqual(n.rows[1],prior['rows'][1])
        with self.assertRaises(ValueError):n.export('vtt','reviewed')
        self.assertEqual(Project.load(n.json()).json(),n.json())
        with self.assertRaises(ValueError):n.check(1)
    def test_reject_edited_history(self):
        for key,val in [('issues',['quantity_role']),('target','5 pages'),('checked',False),('approval',None)]:
            prior=copy.deepcopy(self.old());prior['rows'][0][key]=val
            with self.assertRaises(ValueError):Project.load(prior)

if __name__=='__main__':unittest.main()
