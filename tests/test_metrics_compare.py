import copy, unittest
from caption_pack.metrics_compare import compare

def row(stage, rid, *, kind='synthetic', code='OB2-ABCDEF2345', seconds=30, omissions=0):
    return {'schema':'openbox2-anonymous-metrics-v3','edition':'v07','record_id':rid,'kind':kind,
      'elapsed_seconds':seconds,'timing':'manual' if seconds is not None else 'unknown','timer_resumes':0,'reviewed_segments':4,
      'independently_found_omissions':omissions,'independently_found_reversals_or_number_errors':None,
      'edited_segments':1,'outcome':'completed','helpfulness':'unknown','assistance':'none','work_reopened':'no',
      'comparison':{'stage':stage,'code':code}}

class MetricsComparison(unittest.TestCase):
 def setUp(self):self.first=row('first','m-000000000000000000000001');self.reuse=row('reuse_different_input','m-000000000000000000000002',seconds=None,omissions=None)
 def test_pair_and_unmeasured(self):
  out=compare(self.first,self.reuse)
  self.assertIsNone(out['values']['elapsed_seconds']['difference_reuse_minus_first'])
  self.assertFalse(out['values']['independently_found_omissions']['comparable'])
  self.assertIn('not verified',out['pairing'])
 def test_reject_wrong_pair_duplicate_and_mixed_kind(self):
  for mutate in [lambda a,b:b['comparison'].update(code='OB2-AAAAAA2222'),lambda a,b:b.update(record_id=a['record_id']),lambda a,b:b.update(kind='actual'),lambda a,b:b['comparison'].update(stage='first')]:
   a,b=copy.deepcopy(self.first),copy.deepcopy(self.reuse);mutate(a,b)
   with self.assertRaises(ValueError):compare(a,b)
 def test_reject_extra_and_zero_as_missing(self):
  a,b=copy.deepcopy(self.first),copy.deepcopy(self.reuse);a['source_text']='no'
  with self.assertRaises(ValueError):compare(a,b)
  b=copy.deepcopy(self.reuse);b['elapsed_seconds']=0;b['timing']='manual'
  with self.assertRaises(ValueError):compare(self.first,b)

if __name__=='__main__':unittest.main()
