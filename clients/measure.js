'use strict';
const by=id=>document.getElementById(id),form=by('form');
let ms=0, begin=null, interval=null, paused=0, unreliable=false;
const codePattern=/^OB2-[A-Z2-7]{10}$/;
const randomCode=()=>{
  const bytes=new Uint8Array(10);crypto.getRandomValues(bytes);
  return 'OB2-'+[...bytes].map(n=>'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'[n&31]).join('');
};
const recordId=()=>{
  const bytes=new Uint8Array(12);crypto.getRandomValues(bytes);
  return 'm-'+[...bytes].map(n=>n.toString(16).padStart(2,'0')).join('');
};
const say=text=>{by('status').textContent=text};
function invalidate(){
  by('consent').checked=false;
  by('export').disabled=true;
  say('');
}
function delta(){return begin?Math.max(performance.now()-begin.mono,0):0}
function show(){
  const value=Math.floor((ms+delta())/1000);
  by('clock').textContent=[Math.floor(value/60),value%60].map(x=>String(x).padStart(2,'0')).join(':');
  by('seconds').disabled=Boolean(begin)||ms>0;
  by('toggle').disabled=by('seconds').value!==''&&!begin;
  by('consent').disabled=Boolean(begin)||loading;
}
function stop(){
  if(!begin)return;
  const step=delta();
  if(Math.abs(Date.now()-begin.wall-step)>1500)unreliable=true;
  ms+=step;
  clearInterval(interval);interval=null;begin=null;
  by('toggle').textContent='교정 시간 계속';
  show();
}
by('toggle').onclick=()=>{
  invalidate();
  if(begin){stop();return}
  if(by('seconds').value!=='')return;
  if(ms>0)paused++;
  begin={wall:Date.now(),mono:performance.now()};
  interval=setInterval(show,250);
  by('toggle').textContent='일시 정지';
  show();
};
by('reset').onclick=()=>{
  stop();ms=0;paused=0;unreliable=false;by('seconds').value='';
  by('toggle').textContent='교정 시간 시작';
  invalidate();show();
};
// A first-use code is never derived from a previously pasted or imported code.
const stageBox=by('comparisonStage'), codeBox=by('comparisonCode');
const fileBox=by('firstMetrics'), declare=by('differentInput');
const sample=()=>new FormData(form).get('kind');
let version=0, loading=false, imported=false;
function notify(text){by('codeState').textContent=text;}
function dropCode(){
  ++version;
  loading=imported=false;
  codeBox.value='';
  fileBox.value='';
  codeBox.readOnly=stageBox.value==='first';
  declare.checked=false;
  notify('');
  invalidate();show();
}
function comparisonUI(){
  dropCode();
  const stage=stageBox.value;
  by('comparisonCodeBox').hidden=stage==='unlinked';
  by('reuseBox').hidden=stage!=='reuse_different_input';
  by('newComparisonCode').hidden=stage!=='first';
  by('firstHint').hidden=stage!=='first';
  declare.required=stage==='reuse_different_input';
  if(stage==='first')codeBox.value=randomCode();
}
stageBox.onchange=comparisonUI;
by('newComparisonCode').onclick=comparisonUI;
by('forgetFirst').onclick=()=>{dropCode();codeBox.focus();};
for(const field of form.querySelectorAll('[name=kind]'))field.addEventListener('change',()=>{
  if(stageBox.value==='reuse_different_input'){
    dropCode();notify('작업 구분에 맞는 첫 기록을 다시 선택하거나 코드를 입력하세요.');
  }
});
codeBox.oninput=()=>{
  ++version;loading=imported=false;
  fileBox.value='';declare.checked=false;notify('');invalidate();show();
};
fileBox.addEventListener('cancel',()=>{dropCode();notify('선택을 취소했습니다.');});
fileBox.onchange=async()=>{
  const file=fileBox.files[0];
  dropCode();
  const turn=version;
  if(!file||stageBox.value!=='reuse_different_input')return;
  loading=true;codeBox.readOnly=true;notify('첫 기록을 확인하고 있습니다.');show();
  try{
    if(file.size>32768)throw Error();
    const raw=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(await file.arrayBuffer());
    const obj=BXMetricsSchema.valid(BXMetricsSchema.parse(raw));
    if(turn!==version)return;
    if(obj.comparison.stage!=='first')throw Error();
    if(obj.kind!==sample()){
      notify('첫 사용과 이번 작업의 구분이 다릅니다. 실제 작업과 연습을 따로 비교하세요.');
      return;
    }
    codeBox.value=obj.comparison.code;
    imported=true;
    notify('첫 사용 파일에서 비교 코드만 가져왔습니다. 이번 작업의 수치는 직접 입력하세요.');
  }catch{
    if(turn===version)notify('첫 사용으로 저장한 지표 JSON을 선택하세요. 작업 사본이나 자막은 사용할 수 없습니다.');
  }finally{
    if(turn===version){loading=false;codeBox.readOnly=imported;invalidate();show();}
  }
};
form.addEventListener('input',e=>{if(e.target!==by('consent')){invalidate();show()}});
by('consent').onchange=()=>{by('export').disabled=!by('consent').checked||Boolean(begin)||loading};
window.addEventListener('pageshow',e=>{if(e.persisted){stop();comparisonUI();}});
const num=k=>by(k).value===''?null:by(k).valueAsNumber;
form.onsubmit=e=>{
  e.preventDefault();
  if(begin||loading||!by('consent').checked||!form.reportValidity())return;
  const reviewed=num('reviewed'),outcome=by('outcome').value;
  if(!reviewed&&outcome==='completed')return say('완료한 작업은 검토한 구간 수를 확인하세요.');
  if(['meaning','omitted','edited'].some(k=>num(k)!==null&&(num(k)>reviewed||reviewed===0)))
    return say('문제가 있거나 수정한 구간 수는 검토한 구간 수 이내로 적으세요. 검토 전이면 빈칸으로 두세요.');
  const manual=num('seconds'),sec=manual??(ms>0&&!unreliable&&ms<=86400000?ms/1000:null);
  const stage=by('comparisonStage').value;
  const comparisonCode=by('comparisonCode').value.trim().toUpperCase();
  if(stage!=='unlinked'&&!codePattern.test(comparisonCode))return say('비교하려면 첫 기록에서 만든 무작위 비교 코드를 정확히 입력하세요.');
  if(stage==='reuse_different_input'&&!declare.checked)return say('다른 자막으로 작업했는지 확인하세요.');
  const row={
    schema:'openbox2-anonymous-metrics-v3',edition:'v07',record_id:recordId(),kind:new FormData(form).get('kind'),
    elapsed_seconds:sec===null?null:Math.max(.001,Math.round(sec*1000)/1000),
    timing:manual!==null?'manual':sec!==null?'timer':ms>0?'unreliable':'unknown',
    timer_resumes:paused, reviewed_segments:reviewed,
    independently_found_omissions:num('omitted'), independently_found_reversals_or_number_errors:num('meaning'),
    edited_segments:num('edited'),outcome,helpfulness:by('help').value,assistance:by('assistance').value,
    work_reopened:by('resumed').value,
    comparison:stage==='unlinked'?{stage,code:null}:{stage,code:comparisonCode}
  };
  try{BXMetricsSchema.valid(row);}catch{return say('지표 형식을 확인하세요. 저장하지 않았습니다.');}
  const file=new Blob([JSON.stringify(row,null,2)+'\n'],{type:'application/json'});
  const a=document.createElement('a');
  a.href=URL.createObjectURL(file);a.download=stage==='first'?'openbox2-first.json':stage==='reuse_different_input'?'openbox2-reuse.json':'openbox2-anonymous-metrics.json';
  a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000);
  invalidate();
  say((sec===null?'교정 시간은 미측정으로 남겼습니다. ':'')+'집계값만 내려받기를 요청했습니다. '+(stage==='first'?'다음 자막 작업에서 이 파일을 선택하면 비교 코드를 가져옵니다.':'자막 원문과 번역은 포함하지 않습니다.'));
};
comparisonUI();invalidate();show();
