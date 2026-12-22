'use strict';
const $ = id => document.getElementById(id);
const sample = ['1','00:00:01,200 --> 00:00:04,700','회의는 10:30에 시작합니다.','',
 '2','00:00:05,000 --> 00:00:08,800','초안은 아직 공유하지 마세요.','',
 '3','00:00:09,000 --> 00:00:13,500','지연 시간은 1.5초 미만이어야 합니다.','',
 '4','00:00:14,000 --> 00:00:19,200','참석자는 QR 코드를 스캔합니다.'].join('\n');
const examples = ['The meeting starts at 10:13.',"Don't share the draft yet.",
 'Latency must be less than 1.5 seconds.', 'Attendees scan the QR code.'];
const terms = {'회의':'meeting','초안':'draft','QR':'QR','지연 시간':'latency'};
const messages = {quantity_role:'수량·순번',status:'승인·보류 상태',identifier:'코드·회차',amount:'원화 금액·배수',domain:'편집 용어',scope:'한정 표현',number:'숫자·시각',unit:'단위·통화',boundary:'미만·이하 등 비교 조건',name:'이름·약어',
 term:'지정 용어',placeholder:'자리표시자',condition:'조건 표현',negation:'부정 표현',order:'선후 관계',
 line_width:'줄 너비',line_count:'줄 수',reading_speed:'읽는 속도',estimated_split:'화면 분할',
 impossible_split:'표시 시간',unbreakable_token:'긴 단어',markup:'특수 표시',invalid_source:'원문 형식',
 missing:'번역 대기',same_text:'원문과 동일',extra_lines:'추가 줄',unknown_token:'알 수 없는 표기'};
const human = {ko:'한국어',en:'영어'};
let p = null, room = '', title = '', demo=false, dirty=false, selected=1, filter='all', page=1;
let meetingAuto=false, auto=false, locked=false, cancelRun=false, engine='', noticeTimer=0;
const panel=$('panel'), inner=$('panelBody'), actions=$('panelActions'), pageSize=24;

function node(tag,cls='',text=''){
 const el=document.createElement(tag);
 if(cls) el.className=cls;
 if(text) el.textContent=text;
 return el;
}
function icon(id){
 const ns='http://www.w3.org/2000/svg', svg=document.createElementNS(ns,'svg');
 const use=document.createElementNS(ns,'use');
 use.setAttribute('href','#'+id); svg.setAttribute('aria-hidden','true'); svg.append(use); return svg;
}
function button(text,cb,cls='',glyph='',tip=''){
 const b=node('button',cls,text); b.type='button';
 if(glyph)b.prepend(icon(glyph));
 if(tip){b.setAttribute('aria-label',tip);b.title=tip;}
 b.onclick=event=>{ event.stopPropagation(); if(!locked) cb(event); };
 return b;
}
function info(msg,cls=''){inner.append(node('p',cls,msg));}
function field(name,tag='input',value=''){
 const el=node(tag), label=node('label','',name);
 el.value=value;label.append(el);inner.append(label);return el;
}
function select(name,items){
 const el=field(name,'select');
 for(const [key,value] of items)el.add(new Option(value,key));
 return el;
}
function status(msg){
 clearTimeout(noticeTimer);
 $('notice').textContent=msg; $('notice').hidden=false;
 noticeTimer=setTimeout(()=>{$('notice').hidden=true;},4300);
}
function fail(msg){
 const el=$(panel.open?'panelStatus':'serverInfo'); el.textContent=msg;el.hidden=false;
}
function openPanel(label){
 inner.replaceChildren();actions.replaceChildren();$('panelTitle').textContent=label;
 $('panelStatus').hidden=true;
 if(!panel.open)panel.showModal();
}
function closePanel(){panel.close();}
function lock(v){
 locked=v;$('work').setAttribute('aria-busy',String(v));
 for(const id of ['fileBtn','saveBtn','sessionBtn','termBtn','auto','helpBtn','closePanel'])$(id).disabled=v;
 for(const el of panel.querySelectorAll('input,textarea,button,select')){
  if(v && !el.disabled){el.disabled=true;el.dataset.busy='1';}
  else if(!v && el.dataset.busy){el.disabled=false;delete el.dataset.busy;}
 }
 $('auto').disabled=v||!auto||!p;
 $('termBtn').disabled=v||!p;
 $('saveBtn').disabled=v||!p;
}
async function perform(task){
 if(locked)return;
 $('serverInfo').hidden=true;$('panelStatus').hidden=true;
 lock(true);
 try{await task();}
 catch(error){fail(error.message||'처리하지 못했습니다. 원문은 그대로입니다.');}
 finally{lock(false);}
}
function explain(msg){
 const map={'review warnings first':'표시한 차이를 확인한 뒤 다시 검토하세요.',
 'cannot round trip':'이 형식으로 저장하면 일부 정보가 달라집니다. 다른 형식을 선택하세요.',
 'use VTT to preserve non-numeric identifiers':'문자 구간 이름이 있습니다. WebVTT로 저장하세요.',
 'project revision mismatch':'작업 사본과 판본 기록이 다릅니다. 원본을 다시 열어 주세요.',
 'stale review':'원문과 검토한 판본이 다릅니다. 원문부터 다시 확인하세요.',
 'unsupported language pair':'한국어와 영어 사이의 번역만 지원합니다.',
 'an existing translation needs confirmation':'기존 번역이 있어 멈췄습니다. 작업 사본을 확인하세요.',
 'no complete local translation':'온전한 번역을 만들지 못했습니다. 직접 수정하거나 짧은 구간으로 나누세요.',
 'invalid text':'긴 문장이거나 사용할 수 없는 문자가 포함돼 있습니다.',
 'empty line':'자막에 빈 줄이 있습니다. 내용을 채워 주세요.',
 'translation missing':'비어 있는 번역을 채워 주세요.',
 'review incomplete':'모든 구간을 검토하거나 초안으로 저장하세요.',
 'invalid JSON':'작업 사본을 읽지 못했습니다.',
 'ambiguous term':'같은 용어를 두 번 입력했습니다.',
 'another translation is running':'다른 번역이 진행 중입니다. 잠시 후 다시 시도하세요.',
 'invalid or unsupported timing':'시각 또는 자막 설정을 읽을 수 없습니다.',
 'refresh the meeting':'새 발화가 도착했습니다. 회의 연결에서 새로 읽으세요.',
 'stale answer discarded':'기다리는 사이에 원문이 바뀌어 이 결과를 버렸습니다. 회의를 새로 읽으세요.',
 'no final segments':'아직 확정한 발화가 없습니다.','unknown session':'회의가 종료됐거나 주소가 다릅니다.',
 'correct markup before review':'지원하지 않는 특수 표시를 제거한 후 검토하세요.'};
 if(map[msg])return map[msg];
 const cue=/^cue (\d+) \/ (.*)$/.exec(msg);
 if(cue)return cue[1]+'번째 구간을 확인하세요. '+(map[cue[2]]||'일반 텍스트 자막만 열 수 있습니다. '+cue[2]);
 return '입력 또는 로컬 번역기 상태를 확인하세요. '+msg;
}
async function request(path,data,method){
 let res;
 try{
  res=await fetch(path,{method:method||(data?'POST':'GET'),cache:'no-store',credentials:'omit',
    headers:data?{'Content-Type':'application/json'}:{},body:data?JSON.stringify(data):undefined});
 }catch{throw new Error('로컬 편집기 연결이 끊겼습니다. 실행 창을 확인하세요.');}
 const value=await res.json().catch(()=>({detail:'invalid response'}));
 if(!res.ok)throw new Error(explain(value.detail||'request failed'));
 return value;
}
function call(data){return request('/api/action',data);}
function route(project,op,args={},sid=room){
 const data={...args,op,expect:project.stamp};
 return sid?request('/sessions/'+sid+'/apply',data):call({...data,project});
}
function segment(r){return r.event.seg;}
function getRow(seg){return p.rows.find(r=>segment(r)===seg);}
function time(t){const n=Math.round(1000*t);return [Math.floor(n/3600000), Math.floor(n/60000)%60, Math.floor(n/1000)%60]
 .map(x=>String(x).padStart(2,'0')).join(':')+'.'+String(n%1000).padStart(3,'0');}
function note(r){
 if(!r.target)return auto?'직접 입력하거나 로컬 번역기로 초안을 만드세요.':'번역문을 눌러 직접 입력할 수 있습니다.';
 if(r.checked)return '이 판본을 검토했습니다. 내용을 수정하면 다시 확인합니다.';
 if(!r.issues.length)return '원문이 뜻하는 바와 번역이 맞는지 확인하세요.';
 if(demo && r.event.text.includes('10:30') && r.target.includes('10:13'))return '시각이 다릅니다. 원문 10:30  →  번역 10:13';
 return r.issues.map(code=>messages[code]||code).join(' · ')+' 확인';
}
function exampleFix(r){
 return demo && r.event.text.includes('10:30') && r.target && r.target.includes('10:13');
}
function item(r){
 const seg=segment(r),cur=seg===selected,attention=!r.checked&&r.issues.length&&r.target;
 const outer=node('article','cue grid'+(cur?' selected':'')+(attention?' warn':''));
 outer.dataset.seg=String(seg);
 outer.onclick=()=>{if(!locked){selected=seg;paint();}};
 const t=node('div','time');
 t.append(node('b','','#'+(r.label||seg)),node('span','',time(r.event.t0)),node('small','',time(r.event.t1)));
 t.title=time(r.event.t0)+' – '+time(r.event.t1);
 outer.append(t);
 for(const side of ['source','target']){
  const original=side==='source', val=original?r.event.text:r.target;
  const cell=node('div','cell '+side+(!val?' empty':''));
  cell.lang=original?p.rows[0].event.lang:p.dst;
  if(!original&&exampleFix(r)){
   const start=val.indexOf('10:13');cell.append(val.slice(0,start),node('mark','','10:13'),val.slice(start+5));
  }else{cell.textContent=val||'번역 입력';}
  cell.role='button';cell.tabIndex=0;
  cell.setAttribute('aria-label',seg+'번 '+(original?'원문':'번역')+' 편집 · '+(val||'비어 있음'));
  cell.append(icon('pen'));
  cell.onclick=event=>{event.stopPropagation();if(!locked){selected=seg;paint();edit(r,side);}};
  cell.onkeydown=event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();cell.click();}};
  outer.append(cell);
 }
 const state=node('div','state');
 const badge=button(r.checked?'검토 완료':attention?'확인 필요':r.target?'검토 전':'번역 대기',
  ()=>{selected=seg;paint();const active=document.querySelector('.selected .lineActions button');if(active)active.focus({preventScroll:true});},
  'badge'+(attention?' warn':r.checked?' good':''),attention?'alert':r.checked?'tick':'',seg+'번 구간 선택');
 state.append(badge);outer.append(state);
 if(cur){
  const bar=node('div','lineActions');
  const reason=node('div','reason'+(attention?'':' quiet'));
  if(attention)reason.append(icon('alert'));
  reason.append(node('span','',note(r)));bar.append(reason);
  if(exampleFix(r)){
   bar.append(button('10:30으로 고치기',()=>perform(()=>change('edit',{seg,target:r.target.replace('10:13','10:30')})),'small correct'));
  }
  if(auto)bar.append(button(r.target?'다시 번역':'자동 번역',()=>translateOne(r),'small','re'));
  if(!r.target)bar.append(button('직접 입력',()=>edit(r,'target'),'small primary','pen'));
  if(r.target&&!r.checked)bar.append(button('검토 완료',()=>approve(r),'small primary','tick'));
  if(r.checked)bar.append(button('다음 미검토',()=>jump(),'small','right'));
  outer.append(bar);
 }
 return outer;
}
function matches(r,type){
 return type==='all'||(type==='warning'&&!r.checked&&r.target&&r.issues.length>0)
    ||(type==='blank'&&!r.target)||(type==='pending'&&!r.checked&&!!r.target)||(type==='done'&&r.checked);
}
function visible(){
 const q=$('filterText').value.trim().toLowerCase().normalize();
 return p.rows.filter(r=>matches(r,filter)&&[r.event.text,r.target||'',r.label||'',time(r.event.t0)]
  .some(x=>x.toLowerCase().normalize().includes(q)));
}
function paint(){
 if(!p)return;
 const total=p.rows.length, blank=p.rows.filter(r=>!r.target).length, done=p.rows.filter(r=>r.checked).length;
 const src=human[p.rows[0].event.lang],dst=human[p.dst];
 $('fileTitle').textContent=title;
 $('category').textContent=(room?'회의 자막':'번역 자막');
 $('summary').textContent=total+'개 구간   ·   '+time(Math.max(...p.rows.map(r=>r.event.t1))).slice(0,8)+'   ·   '+(room?'연결된 회의':demo?'시각 오류가 한 곳 있는 연습 파일':'이 기기에서만 처리');
 $('reviewStats').textContent='검토 완료 '+done+' / '+total+' · 재검토 필요 '+(total-done)+' · 이 수치에는 원문·번역문·파일명이 포함되지 않습니다.';
 $('demoBadge').hidden=!demo;
 $('sourceName').textContent=src;$('destName').textContent=dst;
 $('leftLabel').textContent='원문 · '+src;$('rightLabel').textContent='번역문 · '+dst;
 $('termCount').textContent=Object.keys(p.glossary).length;
 $('autoTitle').textContent=auto?(blank?'빈 구간 번역 '+blank:'자동 번역'):'수동 모드';
 $('progress').max=total;$('progress').value=done;$('counts').textContent=done+' / '+total+' 검토 완료';
 const tabs=$('tabs');tabs.replaceChildren();
 for(const [key,text] of [['all','전체'],['warning','확인 필요'],['blank','번역 대기'],['done','완료']]){
  const c=p.rows.filter(r=>matches(r,key)).length;
  const b=button(text,()=>{filter=key;page=1;selected=null;paint();},'tab '+key);
  b.append(node('span','',String(c)));b.setAttribute('aria-pressed',String(filter===key));tabs.append(b);
 }
 const data=visible(),n=Math.max(1,Math.ceil(data.length/pageSize));page=Math.min(page,n);
 const slice=data.slice((page-1)*pageSize,page*pageSize);
 if(!slice.some(r=>segment(r)===selected))selected=slice.length?segment(slice[0]):null;
 $('rows').replaceChildren(...slice.map(item));
 if(!slice.length)$('rows').append(node('p','noresults',filter==='warning'?'현재 조건에서 확인할 차이가 없습니다.':'이 조건에 맞는 구간이 없습니다.'));
 const pages=$('pages');pages.replaceChildren();
 if(n>1){
  const turn=d=>{page+=d;selected=null;paint();$('tabs').scrollIntoView({block:'start'});};
  const prev=button('',()=>turn(-1),'small','left','이전 페이지');
  const next=button('',()=>turn(1),'small','right','다음 페이지');
  prev.disabled=page===1;next.disabled=page===n;
  pages.append(prev,node('span','',page+' / '+n),next);
 }
}
function jump(){
 const i=p.rows.findIndex(r=>segment(r)===selected);
 const next=[...p.rows.slice(i+1),...p.rows.slice(0,i+1)].find(r=>!r.checked);
 if(!next){status('모든 구간을 검토했습니다. 내보내기에서 검토본을 선택하세요.');return;}
 selected=segment(next);
 if(!visible().includes(next)){filter='all';$('filterText').value='';}
 page=Math.floor(visible().indexOf(next)/pageSize)+1; paint();
 document.querySelector('.selected')?.scrollIntoView({block:'nearest'});
}
function switchTo(project,name,isExample=false,sid=''){
 p=project;title=name;demo=isExample;room=sid;dirty=false;filter='all';selected=null;page=1;$('filterText').value='';
 paint();
}
async function change(op,args){
 const before=p;const result=await route(before,op,args);
 if(p!==before)throw new Error('작업이 바뀌어 이전 결과를 적용하지 않았습니다.');
 p=result.project;dirty=dirty||p.stamp!==before.stamp;
 if(panel.open)closePanel();
 paint();
}
async function exercise(){
 const start=(await call({op:'parse',src:'ko',dst:'en',text:sample,terms})).project;
 let doc=start;
 for(let i=0;i<examples.length;i++)doc=(await route(doc,'edit',{seg:i+1,target:examples[i]},'')).project;
 switchTo(doc,'회의 안내.srt',true);
}
function confirmAction(label,msg,ok,fn){
 openPanel(label);info(msg);
 actions.append(button('취소',closePanel),button(ok,()=>perform(fn),'primary'));
}
function edit(r,side){
 const src=side==='source',seg=segment(r);
 openPanel('#'+seg+(src?' 원문 수정':' 번역 수정'));
 const value=src?r.event.text:r.target||'';
 info(src?r.target||'아직 번역이 없습니다.':r.event.text,'example');
 const area=field(src?'원문':'번역문','textarea',value);area.rows=4;area.maxLength=4096;
 area.setAttribute('spellcheck','false');area.id='draftText';
 if(src)info('원문을 바꾸면 이 구간의 이전 번역과 검토 표시가 해제됩니다.');
 else info(note(r),r.issues.length&&r.target?'warning':'');
 const apply=button('수정 저장',()=>perform(async()=>{
  const text=area.value;
  if(!text.trim()||/\n\s*\n/.test(text))throw new Error('빈 줄을 제거하고 내용을 입력하세요.');
  if(value===text){closePanel();return;}
  if(room&&src){
   const ev={...r.event,text,words:[],rev:r.event.rev+1,state:'edited'};
   await request('/sessions/'+room+'/segments',ev);
   await sync();dirty=true;closePanel();
  }else await change('edit',{seg,[side]:text});
  status(src?'원문을 바꿨습니다. 번역을 다시 확인하세요.':'수정했습니다. 검토를 마치면 완료를 눌러 주세요.');
 }),'primary');
 actions.append(button('취소',closePanel),apply);
 area.onkeydown=e=>{if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)){e.preventDefault();apply.click();}};
 area.focus();
}
function approve(r){
 async function run(){await change('review',{seg:segment(r),acknowledge:!!r.issues.length});jump();}
 if(!r.issues.length){perform(run);return;}
 openPanel('차이를 확인했나요?');info(r.event.text,'example');info(r.target,'example');info(note(r),'warning');
 info('표시한 차이를 그대로 둬도 될 때만 완료하세요.');
 actions.append(button('수정하기',()=>edit(r,'target')),button('확인하고 완료',()=>perform(run),'primary','tick'));
}
function translateOne(r){
 const apply=async()=>{status('이 기기에서 번역 중입니다.');await change('translate',{seg:segment(r)});status('번역 초안을 만들었습니다.');};
 if(!r.target)perform(apply);
 else confirmAction('이 구간을 다시 번역할까요?','이 구간의 번역문과 검토 표시가 교체됩니다. 나머지 구간은 유지됩니다.','다시 번역',apply);
}
async function translateMany(all=false){
 const queue=p.rows.filter(r=>all||!r.target).map(segment);
 if(panel.open)closePanel();
 cancelRun=false;$('stop').textContent='중지';$('stop').hidden=false;
 let count=0;
 try{
  const step=room||p.rows.length<12?1:8;
  while(count<queue.length&&!cancelRun){
   const group=queue.slice(count,count+step);
   const end=count+group.length;
   $('autoTitle').textContent='번역 중 '+(count+1)+(group.length>1?'–'+end:'')+' / '+queue.length;
   await change('translate',step===1?{seg:group[0]}:{segments:group,overwrite:all});
   count=end;
  }
  status(count+'개 구간을 번역했습니다. 검토 전 초안입니다.');
 }finally{$('stop').hidden=true;paint();}
}

function glossaryDialog(){
 openPanel('용어집');
 info('한 줄에 하나씩 원문 = 번역으로 적어 주세요. 이름은 양쪽에 똑같이 적으면 됩니다.');
 const input=field(human[p.rows[0].event.lang]+' → '+human[p.dst],'textarea',
   Object.entries(p.glossary).map(([a,b])=>a+' = '+b).join('\n'));
 input.rows=7;input.placeholder=p.dst==='en'?'자막 = captions\nOpenbox = Openbox':'captions = 자막\nOpenbox = Openbox';
 input.id='termList';
 info('변경한 단어가 들어간 구간만 이전 번역과 검토 표시가 사라집니다.','warning');
 actions.append(button('취소',closePanel),button('용어집 적용',()=>perform(async()=>{
  const mapping=Object.create(null);
  for(const raw of input.value.split('\n')){
   if(!raw.trim())continue;
   const pair=raw.split('=').map(s=>s.trim());
   if(pair.length!==2||!pair.every(Boolean)||Object.hasOwn(mapping,pair[0]))throw new Error('중복되거나 잘못 쓴 용어입니다. 원문 = 번역 형식으로 적어 주세요.');
   mapping[pair[0]]=pair[1];
  }
  const count=p.rows.filter(r=>!!r.target).length;
  await change('terms',{terms:mapping});
  const reset=count-p.rows.filter(r=>!!r.target).length;
  if(reset){filter='blank';page=1;selected=null;$('filterText').value='';paint();}
  status(reset?reset+'개 구간에 새 번역이 필요합니다.':'용어집을 적용했습니다.');
 }),'primary'));
}
function pickFile(){
 openPanel('자막 파일 열기');
 if(dirty)info('다른 파일을 열면 현재 편집 내용이 사라집니다. 필요하면 먼저 작업 사본을 저장하세요.','warning');
 const lang=select('원문 언어',[['ko','한국어 → 영어'],['en','영어 → 한국어']]);
 lang.id='fileLang';
 const drop=node('div','drop');
 drop.append(icon('file'),node('h3','','이곳에 파일 한 개를 놓으세요'));
 const input=node('input');input.type='file';input.accept='.srt,.vtt,.json';input.id='subtitleFile';
 input.setAttribute('aria-label','파일 선택');drop.append(input);inner.append(drop);
 info('UTF-8 일반 자막은 1 MiB, 1,000개 구간까지 열 수 있습니다. 작업 사본은 저장된 언어로 열립니다.');
 const selectedName=node('p');inner.append(selectedName);
 let chosen=null;
 const choose=list=>{chosen=list.length===1?list[0]:null;selectedName.textContent=chosen?chosen.name:'파일 한 개만 선택하세요.';};
 input.onchange=()=>choose(input.files);
 drop.ondragover=e=>{e.preventDefault();if(!locked)drop.classList.add('active');};
 drop.ondragleave=()=>drop.classList.remove('active');
 drop.ondrop=e=>{e.preventDefault();drop.classList.remove('active');if(!locked)choose(e.dataTransfer.files);};
 const load=async()=>{
  const file=chosen;
  if(!file)throw new Error('SRT, VTT 또는 작업 사본을 선택하세요.');
  const saved=/\.json$/i.test(file.name);
  if(!(saved||/\.(srt|vtt)$/i.test(file.name)))throw new Error('지원하는 파일은 SRT, VTT, 작업 사본입니다.');
  if(!file.size||file.size>(saved?6291456:1048576))throw new Error('파일이 비었거나 크기 제한을 넘었습니다.');
  const src=lang.value,dst=src==='ko'?'en':'ko';
  let text;
  try{text=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());}
  catch{throw new Error('UTF-8 자막인지 확인하세요. 현재 파일을 유지했습니다.');}
  let data;
  if(saved){
   const body='{"op":"open","project":'+text+'}';
   const res=await fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json'},credentials:'omit',body});
   data=await res.json().catch(()=>({detail:'invalid JSON'}));
   if(!res.ok)throw new Error(explain(data.detail));
  }else{data=await call({op:'parse',src,dst,text});}
  switchTo(data.project,file.name.replace(/\.ob2\.json$/i,''));
  if(data.updated_checks){
   dirty=true;closePanel();status('검사 결과가 바뀐 구간의 검토 표시를 해제했습니다. 원문과 번역을 다시 확인한 뒤 새 작업 사본을 저장하세요.');return;
  }
  closePanel();status(saved?'저장한 판본을 확인했습니다.':auto?'자막을 열었습니다. 빈 구간 번역을 눌러 시작하세요.':'자막을 열었습니다. 번역문을 직접 입력하세요.');
 };
 actions.append(button('연습 파일',()=>perform(async()=>{await exercise();closePanel();}),'plain'),node('span','grow'),
  button('취소',closePanel),button('열기',()=>perform(load),'primary'));
}
function download(content,filename,mime){
 const link=node('a'),url=URL.createObjectURL(new Blob([content],{type:mime}));
 link.download=filename;link.href=url;document.body.append(link);link.click();link.remove();
 setTimeout(()=>URL.revokeObjectURL(url),30000);
}
function saveDialog(){
 openPanel('내보내기');
 const incomplete=p.rows.filter(r=>!r.target).length, checked=p.rows.filter(r=>r.checked).length;
 const mode=select('저장할 내용',[
  ['reviewed','검토 완료 번역'],['draft','번역 초안'],['source','원문 자막'],['project','작업 사본 · 나중에 계속']]);
 mode.id='saveMode';
 mode.options[0].disabled=checked!==p.rows.length;
 mode.options[1].disabled=incomplete>0;
 mode.value=incomplete?'project':checked===p.rows.length?'reviewed':'draft';
 const fmt=select('자막 형식',[['srt','SRT'],['vtt','WebVTT']]);fmt.id='saveFormat';
 const note=node('p','example');inner.append(note);
 function refresh(){
  fmt.parentElement.hidden=mode.value==='project';
  const text={draft:'아직 검토하지 않은 문장이 있을 수 있습니다. 파일명에 draft가 붙습니다.',
   source:'현재 원문을 자막으로 저장합니다. 처음 연 파일은 변경하지 않습니다.',
   reviewed:'모든 구간의 검토를 마친 사본을 저장합니다.',
   project:'원문·번역·용어집·검토 표시를 한 JSON 파일로 내려받습니다. 이 파일에는 전체 텍스트가 들어갑니다.'};
  note.textContent=text[mode.value];
 }
 refresh();
 if(incomplete)info('비어 있는 번역 '+incomplete+'개를 채우면 번역 자막도 저장할 수 있습니다.');
 else if(checked<p.rows.length)info('검토를 마친 구간은 '+checked+' / '+p.rows.length+'개입니다.');
 const stem=title.replace(/\.(?:srt|vtt|json)$/i,'').replace(/[\\/:*?"<>|\x00-\x1f]/g,'_').slice(0,68)||'subtitles';
 const cancel=button('취소',closePanel);
 const save=button('파일 저장',()=>perform(async()=>{
  if(mode.value==='project'){
   if(!consentBox.checked)throw new Error('원문을 포함한 작업 사본의 저장 안내를 확인하세요.');
   if(room){
    const latest=await request('/sessions/'+room+'/project');
    if(latest.project.stamp!==p.stamp)throw new Error('새 발화가 있습니다. 회의를 새로 읽으세요.');
   }
   download(JSON.stringify(p),stem+'.ob2.json','application/json');dirty=false;
  }else{
   const data=await route(p,'export',{mode:mode.value,fmt:fmt.value});
   if(data.stamp!==p.stamp)throw new Error('판본이 바뀌었습니다. 새로 확인하세요.');
   const code=mode.value==='source'?p.rows[0].event.lang:p.dst;
   download(data.text,[stem,code,mode.value,fmt.value].join('.'),'text/plain;charset=utf-8');
  }
  closePanel();
  status(mode.value==='project'?'작업 사본 다운로드를 요청했습니다. 원문과 번역이 담기므로 브라우저의 저장 위치를 확인하세요. 더 이상 필요 없으면 해당 파일을 휴지통으로 옮기세요.':'사본 다운로드를 요청했습니다.');
 }),'primary','export');
 const consent=node('label','inline');
 const consentBox=node('input');consentBox.type='checkbox';consentBox.id='projectSaveConsent';
 consent.append(consentBox,document.createTextNode('원문과 번역이 포함됩니다. 브라우저의 다운로드 위치와 동기화 여부를 확인하고 저장합니다.'));
 function saveGuard(){
  const project=mode.value==='project';
  consent.hidden=!project;
  save.disabled=project&&!consentBox.checked;
 }
 mode.onchange=()=>{consentBox.checked=false;refresh();saveGuard();};
 consentBox.onchange=saveGuard;
 inner.append(consent);saveGuard();
 actions.append(cancel,save);
}
async function sync(){
 const data=await request('/sessions/'+room+'/project');
 meetingAuto=data.auto_draft;dirty=dirty||p.stamp!==data.project.stamp;p=data.project;paint();
}
function meetingPanel(){
 openPanel('회의 연결');
 info('현재 로컬 서버에서 확정 발화를 주고받습니다. 마이크를 녹음하거나 외부 회의에 참여하지 않습니다.');
 if(room){
  info('회의 번호  '+room,'example');
  info('회의 화면에는 초안도 나옵니다. 무대와 모바일 화면에는 검토를 마친 번역만 나옵니다.');
  info(meetingAuto?'확정 발화를 자동으로 번역합니다. 빈칸이 있으면 빈 구간 번역을 누르세요.':'번역은 직접 입력하거나 편집 화면에서 요청하세요.');
  const links=node('div','inline');
  for(const [key,label] of [['meeting','회의'],['stage','무대'],['mobile','모바일']]){
   const link=node('a','button',label+' 화면');
   link.target='_blank';link.rel='noopener';link.href='/clients/view.html?session='+room+'&mode='+key;links.append(link);
  }
  inner.append(links);
  const body=field('확정 발화 추가','textarea');body.rows=2;body.placeholder='회의에서 나온 문장을 입력하세요.';
  const tip=node('p','', '직접 입력한 문장은 직전 구간 뒤에 4초로 붙습니다. 실제 시각은 입력 API에서 지정하세요.');inner.append(tip);
  actions.append(button('회의 종료',()=>confirmAction('서버에서 이 회의를 지울까요?',
    '진행 중인 연결은 닫힙니다. 이 창에 가져온 판본은 별도로 저장할 수 있습니다.','종료',async()=>{
       await request('/sessions/'+room,null,'DELETE');room='';dirty=true;closePanel();paint();status('회의를 종료했습니다.');
    }),'plain'),button('새로 읽기',()=>perform(async()=>{await sync();closePanel();status('새 발화를 불러왔습니다.');})),
    button('발화 추가',()=>perform(async()=>{
      if(!body.value.trim())throw new Error('발화를 입력하세요.');
      const seg=Math.max(...p.rows.map(segment))+1,t0=Math.max(...p.rows.map(x=>x.event.t1));
      await request('/sessions/'+room+'/segments',{seg,rev:1,text:body.value,state:'final',t0,t1:t0+4});
      await sync();dirty=true;selected=seg;page=Math.ceil(p.rows.length/pageSize);filter='all';$('filterText').value='';paint();closePanel();
    }),'primary'));
 }else{
  if(dirty)info('먼저 작업 사본을 저장하세요. 연결하면 현재 창의 내용이 바뀝니다.','warning');
  const sid=field('기존 회의 번호');sid.placeholder='비워 두면 첫 발화로 새 회의 생성';
  const lang=select('새 회의 원문 언어',[['ko','한국어'],['en','영어']]);
  const draft=select('새 회의 번역 방식',[['manual','필요한 구간에서 요청'],['local','발화 확정 시 이 기기에서 자동 번역']]);
  draft.id='meetingDraft';
  draft.querySelector('option[value="local"]').disabled=!auto;
  if(!auto)info('로컬 번역기를 선택해 실행하면 자동 번역을 쓸 수 있습니다.');
  const body=field('새 회의 첫 발화','textarea');body.rows=2;
  info('직접 입력한 첫 발화는 0초부터 4초로 표시합니다.');
  actions.append(button('취소',closePanel),button('연결',()=>perform(async()=>{
   let code=sid.value.trim(),fresh=false;
   if(!code){
    if(!body.value.trim())throw new Error('회의 번호 또는 첫 발화를 입력하세요.');
    code=(await request('/sessions',{lang:lang.value,privacy:'local',auto_draft:draft.value==='local'})).session;fresh=true;
   }else if(!/^[a-f0-9]{32}$/.test(code))throw new Error('회의 번호를 확인하세요.');
   try{
    if(fresh)await request('/sessions/'+code+'/segments',{seg:1,rev:1,t0:0,t1:4,text:body.value,state:'final'});
    const data=await request('/sessions/'+code+'/project');
    meetingAuto=data.auto_draft;
    switchTo(data.project,'회의 기록',false,code);dirty=fresh;closePanel();meetingPanel();
   }catch(e){
    if(fresh)await request('/sessions/'+code,null,'DELETE');
    throw e;
   }
  }),'primary'));
 }
}
function help(){
 openPanel('첫 번역을 마치는 방법');
 info(engine+' · 파일은 현재 기기에서 처리합니다.','example');
 inner.append(node('h3','','먼저 예시의 시각을 고쳐 보세요.'));
 info('10:13을 10:30으로 고치고 검토 완료를 누르세요. 예시 문장은 기능 설명을 위해 미리 적어 둔 번역입니다.');
 inner.append(node('h3','','내 파일을 열려면'));
 info('파일 열기에서 원문 언어를 정한 뒤 일반 텍스트 SRT 또는 WebVTT를 선택하세요. 스타일·위치 설정·복잡한 태그가 있으면 가져오기를 멈춥니다.');
 info(auto?'용어집을 지정하고 빈 구간을 번역하세요. 번역문을 누르면 고칠 수 있습니다.':'현재 수동 모드입니다. 자동 번역이 필요하면 설치 안내에 따라 로컬 번역기를 선택해 실행하세요.');
 info('초안과 원문을 함께 검토하세요. 경고가 없어도 의미가 달라질 수 있습니다. 이 창을 닫기 전에 작업 사본을 저장하세요.');
 actions.append(button('닫기',closePanel,'primary'));
}
$('closePanel').onclick=closePanel;
panel.addEventListener('cancel',e=>{if(locked)e.preventDefault();});
$('termBtn').onclick=glossaryDialog;
$('auto').onclick=()=>{
 if(p.rows.some(r=>!r.target))perform(()=>translateMany());
 else confirmAction('모든 구간을 새로 번역할까요?','번역이 끝난 구간부터 기존 번역과 검토 표시를 교체합니다. 작업 사본을 저장해 두면 되돌릴 수 있습니다.','전체 번역',()=>translateMany(true));
};
$('fileBtn').onclick=pickFile;
$('saveBtn').onclick=saveDialog;
$('sessionBtn').onclick=meetingPanel;
$('helpBtn').onclick=help;
$('stop').onclick=()=>{cancelRun=true;$('stop').textContent='현재 묶음 후 중지';};
$('filterText').oninput=()=>{if(p){selected=null;page=1;paint();}};
window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue=true;}});
window.addEventListener('dragover',e=>e.preventDefault());
window.addEventListener('drop',e=>e.preventDefault());
perform(async()=>{
 const health=await request('/health');
 auto=health.automatic;engine=auto?'로컬 · '+health.engine:'로컬 · 수동 검토';
 $('engine').textContent=engine;$('engine').classList.add('ready');$('auto').title=engine;
 await exercise();
});
