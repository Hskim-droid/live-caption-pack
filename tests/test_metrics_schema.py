import copy,json,subprocess,sys
from pathlib import Path
from unittest import TestCase,main
from caption_pack.metrics_compare import valid
from caption_pack.project import strict_json

ROOT=Path(__file__).resolve().parents[1]
def base():
 return {'schema':'openbox2-anonymous-metrics-v3','edition':'v07','record_id':'m-000000000000000000000001','kind':'synthetic','elapsed_seconds':12,'timing':'timer','timer_resumes':0,'reviewed_segments':4,'independently_found_omissions':0,'independently_found_reversals_or_number_errors':None,'edited_segments':1,'outcome':'completed','helpfulness':'unknown','assistance':'none','work_reopened':'no','comparison':{'stage':'first','code':'OB2-ABCDEF2345'}}
def mutate(case):
 x=copy.deepcopy(base());x.update(case.get('set',{}));x.get('comparison',{}).update(case.get('comparison',{}));
 if 'drop' in case:x.pop(case['drop'])
 return x
class SchemaParity(TestCase):
 def test_python_and_js_accept_exact_same_synthetic_bundle(self):
  cases=json.loads((Path(__file__).with_name('metrics_schema_cases.json')).read_text());rows=[mutate(c) for c in cases]
  py=[]
  for row in rows:
   try:valid(row);py.append(True)
   except ValueError:py.append(False)
  program="const {valid}=require('./clients/metrics_schema.js');const x=JSON.parse(require('node:fs').readFileSync(0,'utf8'));process.stdout.write(JSON.stringify(x.map(r=>{try{valid(r);return true}catch{return false}})))"
  js=subprocess.run(['node','-e',program],cwd=ROOT,input=json.dumps(rows),text=True,capture_output=True,check=True,timeout=10)
  self.assertEqual(py,[c['valid'] for c in cases]);self.assertEqual(py,json.loads(js.stdout))
 def test_raw_json_boundary_parity(self):
  raw=json.dumps(base(),separators=(',',':'))
  good_minus_zero=raw.replace('"timer_resumes":0','"timer_resumes":-0')
  bad=[raw.replace('"timing":"timer"','"timing":"bogus","timing":"timer"'),raw.replace('"m-000000000000000000000001"','["m-000000000000000000000001"]'),raw.replace('"timer_resumes":0','"timer_resumes":0.0'),raw.replace('"timer_resumes":0','"timer_resumes":0e0'),raw.replace('"timer_resumes":0','"timer_resumes":00'),raw.replace('{','{"__proto__":null,',1),'\ufeff'+raw,raw.replace('"comparison":{"stage":"first","code":"OB2-ABCDEF2345"}','"comparison":{"stage":"first","code":{"deep":1}}')]
  program="const {parse,valid}=require('./clients/metrics_schema.js');const x=JSON.parse(require('node:fs').readFileSync(0,'utf8'));process.stdout.write(JSON.stringify(x.map(s=>{try{valid(parse(s));return true}catch{return false}})))"
  js=subprocess.run(['node','-e',program],cwd=ROOT,input=json.dumps([raw,good_minus_zero,*bad]),text=True,capture_output=True,check=True,timeout=10)
  py=[]
  for s in [raw,good_minus_zero,*bad]:
   try:valid(strict_json(s));py.append(True)
   except ValueError:py.append(False)
  self.assertEqual(py,[True,True]+[False]*8);self.assertEqual(py,json.loads(js.stdout))
 def test_every_top_level_field_is_required_and_no_extra_is_accepted(self):
  row=base(); fields=list(row)
  for key in fields:
   x=copy.deepcopy(row);x.pop(key)
   with self.subTest(missing=key),self.assertRaises(ValueError):valid(x)
  x=copy.deepcopy(row);x['unexpected']=None
  with self.assertRaises(ValueError):valid(x)
if __name__=='__main__':main()
