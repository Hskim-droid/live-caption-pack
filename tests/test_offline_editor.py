"""No server or model. Exercise mobile quick-start data against the full parser."""
import json,subprocess,shutil,unittest
from pathlib import Path
from caption_pack.subtitles import parse

ROOT=Path(__file__).resolve().parent.parent
SRT='7\n00:00:00,090 --> 00:00:03,010\n첫 줄입니다.\n다음 줄입니다.\n\n13\n00:00:03,010 --> 00:00:05,100\n5건 미만\n'
@unittest.skipUnless(shutil.which('node'),'Node required for browser parity checks')
class OfflineEditor(unittest.TestCase):
    def run_js(self,body,items):
        p=subprocess.run(['node','-e',"""const k=require('./clients/quick-core.js');
const raw=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const values=raw.map(x=>{try{"""+body+"""}catch(e){return null}});console.log(JSON.stringify(values));"""],input=json.dumps(items),cwd=ROOT,text=True,capture_output=True,timeout=12)
        self.assertEqual(p.returncode,0,p.stderr[:230])
        return json.loads(p.stdout)
    def test_roundtrip_ids_text_and_milliseconds(self):
        cases=[SRT,'\ufeff'+SRT.replace('\n','\r\n'),(ROOT/'examples/meeting.srt').read_text(),(ROOT/'examples/briefing.vtt').read_text(),
          'WEBVTT\n\n00:00.083 --> 00:03.200\nHello &amp; good day.\n\nref-01\n00:03.200 --> 00:04.000\nNext &lt; 3\n']
        outs=self.run_js("let doc=k.parse(x);return k.exportText(doc,doc.cues.map(c=>({target:c.source,checked:true})));",cases)
        for before,after in zip(cases,outs,strict=True):
            self.assertIsNotNone(after)
            self.assertEqual(parse(before,'demo','ko'),parse(after,'demo','ko'))
    def test_invalid_input(self):
        bad=['',SRT.replace('13\n','7\n'),SRT.replace('00:00:00,090','00:00:00,09'),SRT.replace('00:00:03,010','00:00:00,090',1),SRT.replace('13\n',''),SRT.replace('미만','미만\u202e'),SRT+'-->',SRT.replace('건','<b>건</b>'),SRT.replace('건','{\\an8}'),SRT.replace('건','&lt;'),SRT.replace('건','\x00'),SRT.replace('건','가'*5000),'WEBVTT\n\n00:00.083 --> 00:03.200 position:50%\nA\n',SRT.replace('13\n00:00:03,010','13\n00:00:00,001'),SRT.replace('7\n00','0\n00',1)]
        self.assertEqual(self.run_js('return k.parse(x).cues.length;',bad),[None]*len(bad))
    def test_review_required_for_every_line(self):
        bad=[[{'target':'Wait','checked':True}],*[ [{'target':'Wait','checked':True},{'target':v,'checked':c}] for v,c in [
           ('Later',False),('Later',1),('Later','yes'),('',True),('A\n\nB',True),('00:00:01,000 --> 00:00:02,000',True),('A\n \nB',True),('<i>B</i>',True)]]]
        self.assertEqual(self.run_js("return k.exportText(k.parse("+json.dumps(SRT)+"),x);",bad),[None]*len(bad))
    def test_batch_binding(self):
        msg='ACDE2345.1 | One\nACDE2345.2 | Two'
        bad=[msg[:-3],msg.split('\n')[0],msg.replace('.2','.1'),msg.replace('ACDE2345','ACDE2346'),msg.replace('.1','.3'),msg+'\nNote',msg.replace('One','<i>X'),msg.replace('Two','-->' ),' '+msg.replace('One','\u202e'),msg.replace('Two','ACDE2345.2 | Two'),msg.replace('One','A | ACDE2345.2 | Two')]
        out=self.run_js("return k.answers(x,['ACDE2345.1','ACDE2345.2']);",[msg,'\n'.join(reversed(msg.split('\n'))),*bad])
        self.assertEqual(out,[['One','Two'],['One','Two']]+[None]*len(bad))
    def test_number_and_polarity_flags(self):
        out=self.run_js("return k.warn(...x);",[
           ['5개','6 items'],['3초 미만','at most 3 seconds'],['승인 보류','Approved'],['공유하지 마세요.','Share it.'],['10:30 시작','Start at 10:30'],['문서 5쪽','Page 5'],['3개','3 items'],['3개','3개']])
        self.assertTrue(all(out[i] for i in (0,1,2,3,5,7)))
        self.assertFalse(out[4]or out[6])

    def test_spreadsheet_cells_cannot_be_formulas(self):
        items=['B\nC','-1','=1+1',' +sum(0)','@A','\u200b=1','＝abc','"foo','\t@x','A\r\n=3',"ok"]
        got=self.run_js('return k.sheetCell(x);',items)
        self.assertEqual(got[0],'B C')
        self.assertEqual(got[-1],'ok')
        self.assertTrue(all(t.startswith("'") for t in got[1:8]))
        self.assertTrue(all(len(t.splitlines())==1 and '\t' not in t for t in got))
        self.assertEqual(got[9],'A =3')

    def test_export_for_own_service(self):
        edits=[{'target':'Check\none', 'checked':True},{'target':'=SUM(A1)', 'checked':True}]
        body='return k.deliver(k.parse('+json.dumps(SRT)+'),x[0],x[1]);'
        result=self.run_js(body,[(edits,'sheets'),(edits,'document'),(edits,'unknown'),(edits[:-1],'document')])
        self.assertEqual(result[1:],[edits[0]['target']+'\n'+edits[1]['target'],None,None])
        rows=[x.split('\t') for x in result[0].split('\n')]
        self.assertEqual(rows[0],['구간','시작(ms)','종료(ms)','원문','번역'])
        self.assertEqual(rows[1],['7','90','3010','첫 줄입니다. 다음 줄입니다.','Check one'])
        self.assertEqual(rows[2][-1],"'=SUM(A1)")
